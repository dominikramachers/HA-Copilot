"""Die dauerhafte Sprachsitzung: Wiederverwenden und Verwerfen, was bei welcher Nachricht mitgeht, Verbrauch je Antwort,
Abbruch und der Weg durch die Web-Schnittstelle. Das Claude-Programm ist nachgestellt (kein Netz, keine Kosten)."""
import asyncio
import json

import pytest
from claude_agent_sdk import ResultMessage, StreamEvent
from fastapi.testclient import TestClient

from app import usage as usagelib
from app import voice_brain
from app.backend import BackendError, ClaudeSdkBackend
from app.ha_tools import HaToolbox, ToolSpec
from app.main import build_ingress_app
from app.voice import VoiceService
from conftest import ADM01, RAW, as_user, parse_with_fixed

HEAD = as_user(ADM01, True)


def text_event(text):
    return StreamEvent(uuid="u", session_id="s", event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}})


def result(total_in=10, total_out=2, error=False):
    return ResultMessage(
        subtype="success", duration_ms=1, duration_api_ms=1, is_error=error, num_turns=1, session_id="s",
        model_usage={"claude-haiku-5-5": {"inputTokens": total_in, "outputTokens": total_out, "costUSD": total_in / 1000}},
        api_error_status=529 if error else None,
    )


class FakeClient:
    """Wie ``ClaudeSDKClient``: merkt sich die Nachrichten; die Antwortzahlen wachsen über die ganze Sitzung."""

    def __init__(self, setup, book):
        self.setup = setup
        self.book = book
        self.prompts = []
        self.connected = self.disconnected = False
        book.clients.append(self)

    async def connect(self):
        self.connected = True

    async def query(self, prompt):
        async for message in prompt:
            self.prompts.append([b["text"] for b in message["message"]["content"]])

    async def receive_response(self):
        if self.book.tool:  # ein Werkzeug der Sitzung aufrufen, wie es das Modell täte
            name, args = self.book.tool
            spec = next(t for t in self.setup.tools if t.name == name)
            self.book.tool_results.append(await spec.handler(args))
        yield text_event("Alles ")
        if self.book.hang:
            await asyncio.sleep(60)
        yield text_event("klar.")
        turns = len(self.prompts)
        yield result(10 * turns, 2 * turns, error=self.book.error)

    async def disconnect(self):
        self.disconnected = True


class Book:
    def __init__(self):
        self.clients = []
        self.hang = False
        self.error = False
        self.tool = None
        self.tool_results = []


def make_backend(tmp_path):
    backend = ClaudeSdkBackend("tok", "claude-sonnet-5-5", tmp_path)
    book = Book()
    backend.voice = voice_brain.Sessions(lambda setup: FakeClient(setup, book))
    return backend, book


def spec(name, answer="ok"):
    async def handler(args):
        return answer

    return ToolSpec(name, f"Werkzeug {name}", {"type": "object", "properties": {}}, handler)


def setup(system="kurz", tools=()):
    return voice_brain.Setup(model="claude-haiku-5-5", system=system, tools=list(tools))


def msg(i, role, content):
    return {"id": i, "role": role, "content": content, "at": "2026-12-25T10:00:00+01:00"}


async def say(backend, message, history, question_id, chat="c1", the_setup=None, **kwargs):
    stream = backend.voice_stream("p", the_setup or setup(), history, message, chat_id=chat, question_id=question_id, **kwargs)
    return "".join([piece async for piece in stream])


def run(coroutine):
    return asyncio.run(coroutine)


# ------------------------------------------------------------------ Was die Sitzung zu sehen bekommt

def test_first_message_brings_history_and_all_states_later_only_the_new_part(tmp_path):
    backend, book = make_backend(tmp_path)
    old = [msg(1, "user", "Guten Morgen"), msg(2, "assistant", "Guten Morgen!")]

    async def main():
        states = {"light.a": "light.a | A | Flur | on"}
        assert await say(backend, "Ist das Licht an?", old, 3, states=states) == "Alles klar."
        history = old + [msg(3, "user", "Ist das Licht an?"), msg(4, "assistant", "Alles klar.")]
        states = {"light.a": "light.a | A | Flur | off", "light.b": "light.b | B | Bad | on"}
        await say(backend, "Und jetzt?", history, 5, states=states)
        await backend.voice.close_all()

    run(main())
    assert len(book.clients) == 1 and book.clients[0].disconnected
    first, second = book.clients[0].prompts
    assert any("Guten Morgen!" in b for b in first) and voice_brain.SNAPSHOT_FULL in first[-2] and first[-1].endswith("Ist das Licht an?")
    assert len(second) == 2  # nur Änderungen und die neue Nachricht, kein Verlauf
    assert second[0].startswith(voice_brain.SNAPSHOT_CHANGED) and "off" in second[0] and "light.b" in second[0]
    assert second[1].endswith("Und jetzt?")


def test_messages_the_session_has_not_seen_are_passed_on(tmp_path):
    backend, book = make_backend(tmp_path)

    async def main():
        await say(backend, "Licht an", [], 1)
        # inzwischen: schneller Pfad über Home Assistant (Frage und Antwort stehen nur in der Datenbank)
        history = [msg(1, "user", "Licht an"), msg(2, "assistant", "Alles klar."), msg(3, "user", "Rollo runter"), msg(4, "assistant", "Rollo fährt.")]
        await say(backend, "Danke", history, 5)
        await backend.voice.close_all()

    run(main())
    second = book.clients[0].prompts[1]
    assert second[0] == voice_brain.MISSED
    assert "Rollo runter" in second[1] and "Rollo fährt." in second[2] and second[-1].endswith("Danke")
    assert not any("Alles klar." in b for b in second)  # die eigene Antwort kennt die Sitzung schon


def test_session_is_rebuilt_when_it_no_longer_fits(tmp_path):
    backend, book = make_backend(tmp_path)

    async def main():
        await say(backend, "eins", [], 1)
        await say(backend, "zwei", [msg(1, "user", "eins")], 2)
        assert len(book.clients) == 1
        await say(backend, "drei", [], 3, chat="c2")  # anderer Chat
        assert len(book.clients) == 2
        await say(backend, "vier", [msg(9, "user", "etwas anderes")], 10, chat="c2")  # die letzte Frage wurde gelöscht
        assert len(book.clients) == 3
        await say(backend, "fünf", [msg(10, "user", "vier")], 11, chat="c2", the_setup=setup(system="andere Vorgaben"))
        assert len(book.clients) == 4
        await backend.voice.close_all()

    run(main())
    assert all(c.disconnected for c in book.clients)


def test_prepared_session_is_used_for_the_first_message(tmp_path):
    backend, book = make_backend(tmp_path)

    async def main():
        await backend.prepare_voice("p", setup(), "")
        assert book.clients[0].connected and book.clients[0].prompts == []  # nichts an Claude gesendet
        await say(backend, "eins", [], 1, chat="neuer-chat")
        await backend.voice.close_all()

    run(main())
    assert len(book.clients) == 1


def test_tools_of_the_current_message_are_used(tmp_path):
    backend, book = make_backend(tmp_path)
    book.tool = ("ha_get_state", {})

    async def main():
        await say(backend, "eins", [], 1, the_setup=setup(tools=[spec("ha_get_state", "erste Antwort")]))
        await say(backend, "zwei", [msg(1, "user", "eins")], 2, the_setup=setup(tools=[spec("ha_get_state", "zweite Antwort")]))
        await backend.voice.close_all()

    run(main())
    assert book.tool_results == ["erste Antwort", "zweite Antwort"]  # dieselbe Sitzung, je Antwort eigene Rechte und Anzeige


def test_usage_counts_each_answer_once(tmp_path, monkeypatch):
    backend, _ = make_backend(tmp_path)
    seen = []
    monkeypatch.setattr(usagelib, "report", lambda *a, **k: seen.append(a))

    async def main():
        await say(backend, "eins", [], 1)
        await say(backend, "zwei", [msg(1, "user", "eins")], 2)
        await backend.voice.close_all()

    run(main())
    assert [(a[2], a[3]) for a in seen] == [(10, 2), (10, 2)]  # die Zahlen des Programms wachsen: nur der Zuwachs zählt
    assert seen[1][4] == pytest.approx(0.01)


def test_stopping_an_answer_closes_the_session(tmp_path):
    backend, book = make_backend(tmp_path)
    book.hang = True

    async def main():
        stream = backend.voice_stream("p", setup(), [], "eins", chat_id="c1", question_id=1)
        assert await anext(stream) == "Alles "
        await stream.aclose()
        await asyncio.sleep(0.05)
        assert backend.voice.get("p") is None and book.clients[0].disconnected

    run(main())


def test_error_and_foreign_content_end_the_session(tmp_path):
    backend, book = make_backend(tmp_path)

    async def main():
        await say(backend, "eins", [], 1, keep=lambda: False)  # z. B. eine Webseite gelesen
        assert backend.voice.get("p") is None
        book.error = True
        with pytest.raises(BackendError):
            await say(backend, "zwei", [], 2)
        assert backend.voice.get("p") is None
        await asyncio.sleep(0.05)

    run(main())
    assert len(book.clients) == 2 and all(c.disconnected for c in book.clients)


def test_second_device_does_not_cut_off_the_running_answer(tmp_path):
    backend, book = make_backend(tmp_path)
    book.hang = True

    async def main():
        first = backend.voice_stream("p", setup(), [], "eins", chat_id="c1", question_id=1)
        assert await anext(first) == "Alles "
        book.hang = False
        await backend.prepare_voice("p", setup(), "c2")  # stört die laufende Antwort nicht
        assert await say(backend, "zwei", [], 2, chat="c2") == "Alles klar."
        assert len(book.clients) == 2 and not book.clients[0].disconnected
        await asyncio.sleep(0.05)
        assert book.clients[1].disconnected  # die zweite wird nicht aufgehoben
        await first.aclose()
        await backend.voice.close_all()

    run(main())


def test_idle_sessions_close_and_the_number_is_limited(tmp_path):
    async def main():
        book = Book()
        sessions = voice_brain.Sessions(lambda s: FakeClient(s, book), idle=0.05)
        first = sessions.open("a", setup())
        await first.ready
        await asyncio.sleep(0.2)
        assert sessions.get("a") is None and book.clients[0].disconnected
        many = voice_brain.Sessions(lambda s: FakeClient(s, book), limit=2)
        for key in ("a", "b", "c"):
            await many.open(key, setup()).ready
        assert many.get("a") is None and many.get("b") and many.get("c")
        await many.close_all()

    run(main())


# ------------------------------------------------------------------ Zustände aus Home Assistant

class Home:
    enabled = True

    def __init__(self):
        self.services = []
        self.states = [
            {"entity_id": "sensor.t", "state": "21.4", "attributes": {"friendly_name": "Temperatur", "unit_of_measurement": "°C"}},
            {"entity_id": "light.flur", "state": "on", "attributes": {"friendly_name": "Flurlicht", "brightness": 128}},
            {"entity_id": "climate.bad", "state": "heat", "attributes": {"current_temperature": 20, "temperature": 22}},
            {"entity_id": "light.geheim", "state": "off", "attributes": {}},
            {"entity_id": "update.core", "state": "on", "attributes": {}},
        ]

    async def call(self, command, timeout=None):
        kind = command["type"]
        if kind == "get_states":
            return self.states
        if kind == "config/area_registry/list":
            return [{"area_id": "f", "name": "Flur"}]
        if kind == "config/entity_registry/list":
            return [{"entity_id": "light.flur", "area_id": "f"}]
        if kind == "config/device_registry/list":
            return []
        if kind == "homeassistant/expose_entity/list":
            return {"exposed_entities": {e: {"conversation": True} for e in ("light.flur", "sensor.t", "climate.bad", "update.core")}}
        if kind == "call_service":
            self.services.append((command["domain"], command["service"]))
            return {}
        raise AssertionError(kind)

    async def pipeline_engines(self):
        return {"stt": False, "tts": False}


def toolbox(ha, filtered=True):
    async def ask(*_):
        return "deny"

    return HaToolbox(
        ha, "execute", limit_to_exposed=filtered, confirm_writes=True, force_confirm=False, ask=ask, record=lambda e: None,
        chat_allowed=lambda: False, allow_chat=lambda: None,
    )


def test_snapshot_lists_only_exposed_entities_switchable_first():
    states = run(toolbox(Home()).snapshot())
    assert list(states) == ["light.flur", "climate.bad", "sensor.t"]
    assert states["light.flur"] == "light.flur | Flurlicht | Flur | on, 50 %"
    assert states["climate.bad"].endswith("heat, ist 20, soll 22") and states["sensor.t"].endswith("21.4 °C")
    assert "light.geheim" in run(toolbox(Home(), filtered=False).snapshot())
    assert len(run(toolbox(Home()).snapshot(limit=1))) == 1


def test_snapshot_block_reports_changes_and_removals():
    before = {"a": "a|on", "b": "b|off"}
    assert voice_brain.snapshot_block(before, before) == ""
    block = voice_brain.snapshot_block({"a": "a|off"}, before)
    assert "a|off" in block and block.endswith(voice_brain.SNAPSHOT_GONE + "b")


# ------------------------------------------------------------------ Web-Schnittstelle

def app_client(store, tmp_path, **options):
    ha = Home()
    raw = {**RAW, "voice": {"access_default": "on"}, "ha_access_default": "write", **options}
    settings = parse_with_fixed(raw, frozenset({"testclient"}))
    backend, book = make_backend(tmp_path)
    app = build_ingress_app(settings, store, backend, ha=ha, voice=VoiceService(settings, ha))
    return TestClient(app), book, ha


def spoken(client, chat, text):
    response = client.post(f"/api/chats/{chat}/send", headers=HEAD, json={"content": text, "voice": True})
    assert response.status_code == 200, response.text
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    return "".join(e.get("text", "") for e in events if e.get("type") == "delta")


def test_spoken_messages_share_one_session_with_few_tools(store, tmp_path):
    client, book, ha = app_client(store, tmp_path)
    with client:
        chat = client.post("/api/chats", headers=HEAD, json={}).json()["id"]
        assert client.post("/api/voice/prepare", headers=HEAD, json={"chat_id": chat}).json() == {"ready": True}
        assert spoken(client, chat, "Ist das Flurlicht an?") == "Alles klar."
        book.tool = ("ha_call_service", {"domain": "light", "service": "turn_off", "entity_ids": ["light.flur"]})
        assert spoken(client, chat, "Mach es aus") == "Alles klar."
    assert len(book.clients) == 1  # vorbereitet und für beide Nachrichten benutzt
    the_setup = book.clients[0].setup
    names = {t.name for t in the_setup.tools}
    assert {"ha_call_service", "ha_search_entities", "memory_save"} <= names <= voice_brain.TOOLS
    assert the_setup.model == "claude-haiku-5-5" and "vorgelesen" in the_setup.system
    assert ha.services == [("light", "turn_off")]
    assert "light.flur | Flurlicht" in "".join(book.clients[0].prompts[0]) and "light.geheim" not in "".join(book.clients[0].prompts[0])


def test_locks_stay_closed_by_voice(store, tmp_path):
    client, book, ha = app_client(store, tmp_path)
    book.tool = ("ha_call_service", {"domain": "lock", "service": "unlock", "entity_ids": ["lock.haustuer"]})
    ha.states.append({"entity_id": "lock.haustuer", "state": "locked", "attributes": {}})
    with client:
        chat = client.post("/api/chats", headers=HEAD, json={}).json()["id"]
        client.post(f"/api/chats/{chat}/send", headers=HEAD, json={"content": "Schloss auf", "voice": True})
    assert ha.services == []


def test_prepare_needs_the_voice_right(store, tmp_path):
    client, book, _ = app_client(store, tmp_path, voice={"access_default": "off"})
    assert client.post("/api/voice/prepare", headers=HEAD, json={}).status_code == 403
    assert book.clients == []
