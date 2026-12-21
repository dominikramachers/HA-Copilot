"""Modellwahl, Websuche (Anbindung und Anzeige), Nutzungslimit-Hinweis und das Verhalten des Claude-Backends dabei."""
import asyncio
import dataclasses
import json

import pytest

from app import backend as be
from app.backend import BackendError, ClaudeSdkBackend, SearchTrace, compose_system, map_error
from app.config import ConfigError, model_label, parse_settings
from app.db import Store
from app.ha_tools import HaToolbox, ToolError
from app.limits import LimitState, shared
from app.main import build_ingress_app
from conftest import ADM01, DORA, RAW, parse_with_fixed
from test_background_run import asgi, jget, new_chat, sse
from test_ha_tools import Asker, FakeHa


def run(coro):
    return asyncio.run(coro)


# ----------------------------------------------------------------------- Konfiguration

def test_model_labels():
    assert model_label("claude-sonnet-5-6") == "Sonnet 5.6"
    assert model_label("claude-opus-4-1-20250805") == "Opus 4.1"
    assert model_label("claude-haiku-5") == "Haiku 5"
    assert model_label("sonnet") == "Sonnet"
    assert model_label("mein-modell-1") == "mein-modell-1"


def test_model_and_web_options():
    s = parse_settings(RAW, frozenset())
    assert s.models == ("claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5") and s.web_access_default == "on" and s.title_model == "claude-haiku-5-5"  # feste Werte
    assert [c["id"] for c in s.model_choices()] == ["claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"]
    # alte Optionen werden nicht mehr gelesen
    old = parse_settings({**RAW, "models": "none", "web_access_default": "off", "title_model": "x-y-z"}, frozenset())
    assert old.models == s.models and old.web_access_default == "on" and old.title_model == "claude-haiku-5-5"
    # ist das Standard-Modell auch in der Liste, steht es nur einmal da
    opus = parse_settings({**RAW, "model": "claude-opus-5-6"}, frozenset())
    assert [c["id"] for c in opus.model_choices()] == ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"]
    profiles = [{**RAW["profiles"][0], "web_access": "off"}, RAW["profiles"][1]]
    s = parse_settings({**RAW, "profiles": profiles}, frozenset())
    assert s.web_level(s.profiles[0]) == "off" and s.web_level(s.profiles[1]) == "on"
    with pytest.raises(ConfigError):
        parse_settings({**RAW, "profiles": [{**RAW["profiles"][0], "web_access": "ja"}]}, frozenset())


# --------------------------------------------------------------------------- Limit-Stand

def test_limit_state_lifecycle_and_persistence(tmp_path):
    store = Store(tmp_path / "t.sqlite3")
    now = [1_000_000.0]
    state = LimitState(store, clock=lambda: now[0])
    assert state.current() == []
    state.update({"status": "allowed", "type": "five_hour", "resets_at": 1_005_000, "utilization": 0.2})
    assert state.current() == []
    state.update({"status": "allowed_warning", "type": "five_hour", "resets_at": 1_005_000, "utilization": 0.85})
    state.update({"status": "allowed_warning", "type": "seven_day", "resets_at": 1_500_000, "utilization": 0.9})
    state.update({"status": "bogus", "type": "x"})  # unbekannter Status wird ignoriert
    assert [i["type"] for i in state.current()] == ["seven_day", "five_hour"]  # höhere Auslastung zuerst
    state.update({"status": "rejected", "type": "five_hour", "resets_at": 1_005_000, "utilization": 1.0})
    assert [(i["type"], i["status"]) for i in state.current()] == [("five_hour", "rejected"), ("seven_day", "allowed_warning")]
    # übersteht einen Neustart
    again = LimitState(store, clock=lambda: now[0])
    assert [i["type"] for i in again.current()] == ["five_hour", "seven_day"]
    # nach der Rücksetzzeit verschwindet die Meldung von allein
    now[0] = 1_006_000
    assert [i["type"] for i in again.current()] == ["seven_day"]
    # ohne bekannte Rücksetzzeit gilt eine Warnung nur begrenzt
    again.update({"status": "allowed_warning", "type": "overage", "resets_at": None, "utilization": None})
    assert "overage" in [i["type"] for i in again.current()]
    now[0] += 7 * 3600
    assert "overage" not in [i["type"] for i in again.current()]
    # „allowed“ räumt auf
    again.update({"status": "allowed", "type": "seven_day", "resets_at": 1_500_000, "utilization": 0.1})
    assert again.current() == []
    assert shared(store) is shared(store)
    store.close()


def test_overview_lists_every_window_even_without_warning(tmp_path):
    store = Store(tmp_path / "t.sqlite3")
    now = [1_000_000.0]
    state = LimitState(store, clock=lambda: now[0])
    assert state.overview() == []
    state.update({"status": "allowed", "type": "seven_day", "resets_at": 1_500_000, "utilization": 0.11})
    state.update({"status": "allowed", "type": "five_hour", "resets_at": 1_005_000, "utilization": 0.29})
    state.update({"status": "allowed", "type": "", "resets_at": None, "utilization": None})  # nichtssagend: wird nicht gezeigt
    rows = state.overview()
    assert [r["type"] for r in rows] == ["five_hour", "seven_day"]  # Sitzung vor Woche
    assert rows[0]["utilization"] == 0.29 and rows[0]["resets_at"] == 1_005_000 and rows[0]["expired"] is False and rows[0]["seen_at"] == 1_000_000
    assert state.current() == []  # ohne Warnung kein Banner
    now[0] = 1_006_000  # Sitzungsfenster ist vorbei
    assert [(r["type"], r["expired"]) for r in state.overview()] == [("five_hour", True), ("seven_day", False)]
    store.close()


def test_overview_shows_an_expired_window_as_reset(tmp_path):
    store = Store(tmp_path / "t.sqlite3")
    now = [1_000_000.0]
    state = LimitState(store, clock=lambda: now[0])
    state.update({"status": "allowed_warning", "type": "five_hour", "resets_at": 1_005_000, "utilization": 0.9})
    assert state.overview()[0]["utilization"] == 0.9 and state.overview()[0]["status"] == "allowed_warning"
    now[0] = 1_005_001  # Fenster ist vorbei: Verbrauch 0, keine Warnung mehr
    row = state.overview()[0]
    assert row["expired"] is True and row["utilization"] == 0.0 and row["status"] == "allowed" and row["resets_at"] == 1_005_000
    store.close()


def test_limit_state_survives_garbage(tmp_path):
    store = Store(tmp_path / "t.sqlite3")
    store.state_set("usage_limits", "{kaputt")
    assert LimitState(store).current() == []
    store.close()


# --------------------------------------------------------------- App: Modell, Web, Limit

def model_app(store, script=None, models=None, **options):
    settings = parse_with_fixed({**RAW, **options}, frozenset({"testclient"}))
    if models == "none":
        settings = dataclasses.replace(settings, models=())
    seen = {"calls": []}

    class Backend:
        async def stream(self, history, message, effort, attachments=None, instructions=None, tools=None, note="", **kw):
            seen["calls"].append({"model": kw.get("model"), "web": kw.get("web"), "tools": sorted(t.name for t in tools or []), "note": note, "kw": sorted(kw)})
            if script:
                await script(kw, {t.name: t.handler for t in tools or []})
            yield "Antwort"

    return build_ingress_app(settings, store, Backend()), seen


def test_me_lists_models_and_web(store):
    async def scenario():
        app, _ = model_app(store)
        me = jget(await asgi(app, "GET", "/api/me"))
        assert me["default_model"] == "claude-sonnet-5-6" and me["web"] is True and me["limits"] == []
        assert me["models"] == [
            {"id": "claude-sonnet-5-6", "label": "Sonnet 5.6", "provider": "claude"},
            {"id": "claude-opus-5-6", "label": "Opus 5.6", "provider": "claude"},
            {"id": "claude-haiku-5-5", "label": "Haiku 5.5", "provider": "claude"},
        ]
        app, _ = model_app(store, models="none", web_access_default="off")
        me = jget(await asgi(app, "GET", "/api/me"))
        assert me["models"] == [] and me["web"] is False

    run(scenario())


def test_model_choice_is_validated_remembered_per_chat_and_default_clears(store):
    async def scenario():
        app, seen = model_app(store)
        chat = await new_chat(app)
        other = await new_chat(app)
        bad = await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Hi", "model": "claude-gibtsnicht"})
        assert bad["status"] == 422 and jget(await asgi(app, "GET", f"/api/chats/{chat}/messages")) == []
        await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Hi", "model": "claude-opus-5-6"})
        assert seen["calls"][-1]["model"] == "claude-opus-5-6"
        listed = {c["id"]: c for c in jget(await asgi(app, "GET", "/api/chats"))}
        assert listed[chat]["model"] == "claude-opus-5-6" and listed[other]["model"] == ""
        # ohne Angabe bleibt das gemerkte Modell dieses Chats
        await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Nochmal"})
        assert seen["calls"][-1]["model"] == "claude-opus-5-6"
        await asgi(app, "POST", f"/api/chats/{other}/send", {"content": "Anderer Chat"})
        assert seen["calls"][-1]["model"] == "claude-haiku-5-5"  # Auto (0.67.0): kurze, leichte Nachricht → Haiku
        # Das Modell der App ausdrücklich wählen: keine Angabe ans Backend, bleibt aber gemerkt (Auto ist kein festes Modell mehr)
        await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Zurück", "model": "claude-sonnet-5-6"})
        assert seen["calls"][-1]["model"] is None
        assert {c["id"]: c for c in jget(await asgi(app, "GET", "/api/chats"))}[chat]["model"] == "claude-sonnet-5-6"
        # Auto ausdrücklich wählen löscht die Merkung
        await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Hallo", "model": "auto"})
        assert seen["calls"][-1]["model"] == "claude-haiku-5-5"
        assert {c["id"]: c for c in jget(await asgi(app, "GET", "/api/chats"))}[chat]["model"] == ""
        # ein später aus der Liste entferntes Modell fällt auf Auto zurück
        store.set_chat_model("adm01", chat, "claude-veraltet")
        await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Analysiere bitte ausführlich die Heizkurve und vergleiche sie mit dem Vorjahr"})
        assert seen["calls"][-1]["model"] is None  # anspruchsvoll, aber Auto nimmt nie Opus: das Modell der App (Sonnet)

    run(scenario())


def test_no_model_list_ignores_nothing_but_rejects_unknown(store):
    async def scenario():
        app, seen = model_app(store, models="none")
        chat = await new_chat(app)
        assert (await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Hi", "model": "claude-opus-5-6"}))["status"] == 422
        await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Hi"})
        assert seen["calls"][-1]["model"] is None

    run(scenario())


def test_web_search_switches(store):
    async def scenario():
        app, seen = model_app(store)
        chat = await new_chat(app)
        await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Recherchiere"})
        call = seen["calls"][-1]
        assert call["web"] is True and "web_fetch" in call["tools"] and "Web: Du kannst im Web suchen" in call["note"]
        assert {"record", "next_id", "on_limit", "web"} <= set(call["kw"])
        await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Ohne Web", "web": False})
        call = seen["calls"][-1]
        assert not call["web"] and "web_fetch" not in call["tools"] and "Web: Du kannst" not in call["note"]
        # per Konfiguration aus, aber für ein Profil an
        profiles = [{**RAW["profiles"][0], "web_access": "on"}, RAW["profiles"][1]]
        app, seen = model_app(store, web_access_default="off", profiles=profiles)
        a, d = await new_chat(app), jget(await asgi(app, "POST", "/api/chats", {}, user=DORA))["id"]
        await asgi(app, "POST", f"/api/chats/{a}/send", {"content": "Hi"})
        assert seen["calls"][-1]["web"] is True
        await asgi(app, "POST", f"/api/chats/{d}/send", {"content": "Hi"}, user=DORA)
        assert not seen["calls"][-1]["web"] and "web_fetch" not in seen["calls"][-1]["tools"]

    run(scenario())


def test_limit_events_reach_the_banner_and_errors_carry_reset_time(store):
    async def scenario():
        async def script(kw, tools):
            kw["on_limit"]({"status": "allowed_warning", "type": "five_hour", "resets_at": 4_102_444_800, "utilization": 0.83})

        app, seen = model_app(store, script)
        chat = await new_chat(app)
        await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Hi"})
        limits = jget(await asgi(app, "GET", "/api/limits"))
        assert limits == [{"type": "five_hour", "status": "allowed_warning", "resets_at": 4_102_444_800, "utilization": 0.83}]
        assert jget(await asgi(app, "GET", "/api/me"))["limits"] == limits
        # fremde Profile sehen denselben Stand (das Limit gehört dem Abo)
        assert jget(await asgi(app, "GET", "/api/limits", user=DORA)) == limits

        async def failing(kw, tools):
            raise BackendError("Das Nutzungslimit deines Abos ist erreicht.", resets_at=4_102_444_800)

        app, _ = model_app(store, failing)
        chat = await new_chat(app)
        events = sse(await asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Hi"}))
        error = events[-1]
        assert error["type"] == "error" and error["resets_at"] == 4_102_444_800 and "erreicht" in error["message"]

    run(scenario())


def test_web_content_makes_later_actions_ask(store):
    async def scenario():
        ha = FakeHa()
        profiles = [{**RAW["profiles"][0], "ha_access": "execute"}, RAW["profiles"][1]]
        results = []

        async def script(kw, tools):
            await tools["ha_call_service"]({"domain": "light", "service": "turn_on", "entity_ids": ["light.kueche"]})
            results.append("ohne Web ausgeführt")
            kw["record"]({"type": "tool", "id": kw["next_id"](), "label": "Websuche: pellets", "status": "ok", "kind": "web", "note": ""})
            await tools["ha_call_service"]({"domain": "light", "service": "turn_off", "entity_ids": ["light.kueche"]})
            results.append("nach Web ausgeführt")

        settings = parse_settings({**RAW, "profiles": profiles}, frozenset({"testclient"}))

        class Backend:
            async def stream(self, history, message, effort, attachments=None, instructions=None, tools=None, note="", **kw):
                await script(kw, {t.name: t.handler for t in tools or []})
                yield "ok"

        app = build_ingress_app(settings, store, Backend(), ha=ha)
        chat = await new_chat(app)
        post = asyncio.create_task(asgi(app, "POST", f"/api/chats/{chat}/send", {"content": "Schalte"}))
        from test_background_run import until

        async def waiting():
            return next(c for c in jget(await asgi(app, "GET", "/api/chats")) if c["id"] == chat)["needs_approval"]

        await until(waiting)
        assert results == ["ohne Web ausgeführt"]  # das Ausschalten nach der Websuche wartet auf Zustimmung
        await asgi(app, "POST", f"/api/chats/{chat}/approve", {"id": 1, "decision": "deny"})
        events = sse(await post)
        approval = next(e for e in events if e["type"] == "approval")
        assert approval["topic"] == "ha" and approval["chat_ok"] is False

    run(scenario())


def test_ha_toolbox_force_confirm_accepts_a_callable():
    flag = {"on": False}
    asker = Asker("allow")
    events = []
    tb = HaToolbox(FakeHa(), "execute", limit_to_exposed=True, confirm_writes=True, force_confirm=lambda: flag["on"], ask=asker, record=events.append,
                   chat_allowed=lambda: False, allow_chat=lambda: None)
    call = next(s for s in tb.specs() if s.name == "ha_call_service").handler
    run(call({"domain": "light", "service": "turn_on", "entity_ids": ["light.kueche"]}))
    assert asker.asked == []
    flag["on"] = True
    run(call({"domain": "light", "service": "turn_off", "entity_ids": ["light.kueche"]}))
    assert len(asker.asked) == 1


# ---------------------------------------------------------------- Claude-Backend (SDK-Nachbau)

def sdk(monkeypatch, messages, record):
    """Ersetzt ``claude_agent_sdk.query`` durch einen Ablauf vorbereiteter Meldungen."""
    import claude_agent_sdk

    async def fake_query(prompt, options):
        record["options"] = options
        for m in messages():
            yield m

    monkeypatch.setattr(claude_agent_sdk, "query", fake_query)


def text_turn(text):
    from claude_agent_sdk import AssistantMessage, StreamEvent, TextBlock

    return [
        StreamEvent("u", "s", {"type": "message_start"}),
        StreamEvent("u", "s", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}),
        AssistantMessage([TextBlock(text)], "m"),
    ]


def result(error=False, status=None):
    from claude_agent_sdk import ResultMessage

    return ResultMessage("success", 1, 1, error, 1, "s", api_error_status=status)


def collect(backend, **kw):
    async def go():
        out, err = [], None
        try:
            async for piece in backend.stream([], "Frage", "low", **kw):
                out.append(piece)
        except BackendError as exc:
            err = exc
        return "".join(out), err

    return run(go())


def test_options_for_plain_web_and_tool_requests(tmp_path):
    b = ClaudeSdkBackend("tok", "claude-sonnet-5-6", tmp_path)
    plain = b._options("low")
    assert plain.tools == [] and plain.disallowed_tools == ["*"] and plain.max_turns == 1 and plain.model == "claude-sonnet-5-6"
    web = b._options("low", web=True, model="claude-opus-5-6")
    assert web.tools == ["WebSearch"] and web.allowed_tools == ["WebSearch"] and not web.disallowed_tools and web.max_turns > 1 and web.model == "claude-opus-5-6"
    assert web.permission_mode == "dontAsk"
    from app.ha_tools import ToolSpec

    async def noop(args):
        return ""

    both = b._options("low", tools=[ToolSpec("x", "d", {"type": "object", "properties": {}}, noop)], web=True)
    assert both.allowed_tools == ["mcp__ki__x", "WebSearch"] and both.tools == ["WebSearch"] and "ki" in both.mcp_servers


def test_web_search_blocks_become_actions_and_limits_are_reported(monkeypatch, tmp_path):
    from claude_agent_sdk import AssistantMessage, RateLimitEvent, RateLimitInfo, ToolResultBlock, ToolUseBlock, UserMessage

    def messages():
        yield RateLimitEvent(RateLimitInfo("allowed_warning", 1_900_000_000, "five_hour", 0.81), "u", "s")
        yield AssistantMessage([ToolUseBlock("t1", "WebSearch", {"query": "Pelletpreis   Oktober\n2026"})], "m")
        yield UserMessage([ToolResultBlock("t1", "Treffer …")])
        yield AssistantMessage([ToolUseBlock("t2", "WebSearch", {"query": "zweite Suche"})], "m")
        yield UserMessage([ToolResultBlock("t2", "Fehler", is_error=True)])
        yield from text_turn("Antwort")
        yield result()

    seen: dict = {}
    sdk(monkeypatch, messages, seen)
    events, limits, counter = [], [], iter(range(1, 50))
    backend = ClaudeSdkBackend("tok", "claude-sonnet-5-6", tmp_path)
    text, err = collect(backend, web=True, record=events.append, next_id=lambda: next(counter), on_limit=limits.append, model="claude-opus-5-6")
    assert err is None and text == "Antwort"
    assert [(e["id"], e["label"], e["status"], e["kind"]) for e in events] == [
        (1, "Websuche: Pelletpreis Oktober 2026", "running", "web"), (1, "Websuche: Pelletpreis Oktober 2026", "ok", "web"),
        (2, "Websuche: zweite Suche", "running", "web"), (2, "Websuche: zweite Suche", "error", "web"),
    ]
    assert events[-1]["note"] == "Die Suche ist fehlgeschlagen."
    assert limits == [{"status": "allowed_warning", "type": "five_hour", "resets_at": 1_900_000_000, "utilization": 0.81, "windows": {}}]
    assert seen["options"].model == "claude-opus-5-6" and seen["options"].tools == ["WebSearch"]


def test_server_side_search_blocks_are_tracked_too():
    from claude_agent_sdk import ServerToolResultBlock, ServerToolUseBlock

    events, counter = [], iter(range(1, 9))
    trace = SearchTrace(events.append, lambda: next(counter))
    trace.seen([ServerToolUseBlock("s1", "web_search", {"query": "x"})])
    trace.seen([ServerToolResultBlock("s1", {"type": "web_search_tool_result_error", "error_code": "unavailable"})])
    assert [e["status"] for e in events] == ["running", "error"]
    trace.seen([ServerToolUseBlock("s2", "web_fetch", {"url": "https://x"})])  # nur die Suche wird gemeldet
    assert len(events) == 2


def test_rate_limit_error_names_the_reset_time(monkeypatch, tmp_path):
    from claude_agent_sdk import RateLimitEvent, RateLimitInfo

    def messages():
        yield RateLimitEvent(RateLimitInfo("rejected", 1_900_000_000, "five_hour", 1.0), "u", "s")
        yield result(error=True, status=429)

    sdk(monkeypatch, messages, {})
    text, err = collect(ClaudeSdkBackend("tok", "claude-sonnet-5-6", tmp_path))
    assert text == "" and err.resets_at == 1_900_000_000 and err.user_message == "Das Nutzungslimit deines Abos ist erreicht."
    # ohne Rücksetzzeit bleibt es bei der allgemeinen Meldung
    sdk(monkeypatch, lambda: iter([result(error=True, status=429)]), {})
    _text, err = collect(ClaudeSdkBackend("tok", "claude-sonnet-5-6", tmp_path))
    assert err.resets_at is None and "später" in err.user_message


def test_unavailable_model_gets_a_hint(monkeypatch, tmp_path):
    from claude_agent_sdk import AssistantMessage

    def messages():
        yield AssistantMessage([], "m", error="invalid_request")
        yield result(error=True)

    sdk(monkeypatch, messages, {})
    _text, err = collect(ClaudeSdkBackend("tok", "claude-sonnet-5-6", tmp_path), model="claude-opus-5-6")
    assert "claude-opus-5-6" in err.user_message and "nicht verfügbar" in err.user_message
    assert map_error("invalid_request") == "Die Anfrage wurde von Claude abgelehnt."


def test_system_prompt_mentions_web_only_when_enabled():
    assert "WebSearch" in compose_system(None, "", tools=False, web=True)
    assert "keinen Zugriff auf Dateien, Geräte oder das Netzwerk; " in compose_system(None, "", tools=False, web=False)
    assert be.NO_TOOLS not in compose_system(None, "", tools=True, web=True)


# ----------------------------------------------------------------------- „Jetzt prüfen“ (Abo-Stand abrufen)

def test_probe_reports_the_limit_state_through_a_tiny_request(monkeypatch, tmp_path):
    from claude_agent_sdk import RateLimitEvent, RateLimitInfo

    def messages():
        yield RateLimitEvent(RateLimitInfo("allowed", 1_900_000_000, "five_hour", 0.4), "u", "s")
        yield RateLimitEvent(RateLimitInfo("allowed", 1_900_500_000, "seven_day", 0.1), "u", "s")
        yield result()

    seen: dict = {}
    sdk(monkeypatch, messages, seen)
    backend = ClaudeSdkBackend("tok", "claude-sonnet-5-6", tmp_path, title_model="claude-haiku-5-5")
    got: list = []
    assert run(backend.probe_limits(got.append)) is True
    assert [g["type"] for g in got] == ["five_hour", "seven_day"] and got[0]["utilization"] == 0.4
    assert seen["options"].model == "claude-haiku-5-5" and seen["options"].max_turns == 1  # kleinstes Modell, eine Runde

    # meldet Claude nichts, sagt die Prüfung das ehrlich
    sdk(monkeypatch, lambda: iter([result()]), seen)
    assert run(backend.probe_limits(got.append)) is False


def test_probe_error_becomes_a_backend_error(monkeypatch, tmp_path):
    sdk(monkeypatch, lambda: iter([result(error=True, status=500)]), {})
    with pytest.raises(BackendError):
        run(ClaudeSdkBackend("tok", "claude-sonnet-5-6", tmp_path).probe_limits(lambda info: None))


def test_subscription_means_token_without_api_key(tmp_path):
    assert ClaudeSdkBackend("tok", "claude-sonnet-5-6", tmp_path).subscription is True
    assert ClaudeSdkBackend("tok", "claude-sonnet-5-6", tmp_path, api_key="sk-ant-x").subscription is False  # der Schlüssel hat Vorrang


def test_limit_info_reads_all_windows_from_unified_windows():
    from claude_agent_sdk import RateLimitInfo

    from app.backend import limit_info

    # so meldet das Programm (ab 2.1.259) den Stand unterhalb der Warnschwelle: oben nur das Fenster, unten alle mit Verbrauch
    raw = {"status": "allowed", "resetsAt": 1_900_000_000, "rateLimitType": "five_hour", "unifiedWindows": {
        "five_hour": {"utilization": 0.12, "resetsAt": 1_900_000_000},
        "seven_day": {"utilization": 0.2, "resetsAt": 1_900_500_000, "status": "allowed"},
        "seven_day_overage_included": {"utilization": 0.5, "resetsAt": 1_900_500_000},  # unbekannte Fenster werden übergangen
        "kaputt": "x",
    }}
    info = limit_info(RateLimitInfo("allowed", 1_900_000_000, "five_hour", None, raw=raw))
    assert info["utilization"] is None and info["type"] == "five_hour"
    assert info["windows"] == {
        "five_hour": {"utilization": 0.12, "resets_at": 1_900_000_000, "status": None},
        "seven_day": {"utilization": 0.2, "resets_at": 1_900_500_000, "status": "allowed"},
    }
    # ohne das Feld (ältere Programmversion) bleibt es leer
    assert limit_info(RateLimitInfo("allowed", None, "five_hour"))["windows"] == {}
    assert limit_info(RateLimitInfo("allowed", None, "five_hour", raw={"unifiedWindows": {"five_hour": {"utilization": True}}}))["windows"] == {}


def test_one_event_updates_every_window_including_the_weekly_limit(tmp_path):
    """Das Programm nennt oben nur das 5-Stunden-Fenster; das Wochenlimit steht nur in ``windows`` (Fehler: blieb auf altem Wert)."""
    store = Store(tmp_path / "t.sqlite3")
    now = [1_000_000.0]
    state = LimitState(store, clock=lambda: now[0])
    state.update({"status": "allowed", "type": "seven_day", "resets_at": 1_500_000, "utilization": 0.77})  # alter Stand vom Vortag
    state.update({"status": "allowed", "type": "five_hour", "resets_at": 1_005_000, "utilization": None, "windows": {
        "five_hour": {"utilization": 0.04, "resets_at": 1_005_000, "status": None},
        "seven_day": {"utilization": 0.2, "resets_at": 1_500_000, "status": "allowed"},
    }})
    rows = {r["type"]: r for r in state.overview()}
    assert rows["five_hour"]["utilization"] == 0.04 and rows["seven_day"]["utilization"] == 0.2
    # gespeichert: übersteht einen Neustart
    assert {r["type"]: r["utilization"] for r in LimitState(store, clock=lambda: now[0]).overview()} == {"five_hour": 0.04, "seven_day": 0.2}
    store.close()


def test_window_without_status_keeps_a_still_valid_warning_of_another_window(tmp_path):
    store = Store(tmp_path / "t.sqlite3")
    state = LimitState(store, clock=lambda: 1_000_000.0)
    state.update({"status": "allowed_warning", "type": "seven_day", "resets_at": 1_500_000, "utilization": 0.9})
    state.update({"status": "allowed", "type": "five_hour", "resets_at": 1_005_000, "windows": {
        "five_hour": {"utilization": 0.1, "resets_at": 1_005_000, "status": None},
        "seven_day": {"utilization": 0.91, "resets_at": 1_500_000, "status": None},
    }})
    assert [(w["type"], w["status"]) for w in state.current()] == [("seven_day", "allowed_warning")]  # Warnung bleibt
    # nach der Rücksetzung des Wochenfensters (neue Rücksetzzeit) ist sie weg
    state.update({"status": "allowed", "type": "five_hour", "resets_at": 1_005_000, "windows": {
        "seven_day": {"utilization": 0.02, "resets_at": 2_100_000, "status": None},
    }})
    assert state.current() == []
    store.close()


def test_missing_number_keeps_the_last_value_of_the_same_window(tmp_path):
    store = Store(tmp_path / "t.sqlite3")
    state = LimitState(store, clock=lambda: 1_000_000.0)
    state.update({"status": "allowed", "type": "five_hour", "resets_at": 1_005_000, "utilization": 0.3})
    state.update({"status": "allowed", "type": "five_hour", "resets_at": 1_005_000, "utilization": None})  # ältere Programmversion
    assert state.overview()[0]["utilization"] == 0.3
    state.update({"status": "allowed", "type": "five_hour", "resets_at": 1_023_000, "utilization": None})  # neues Fenster
    assert state.overview()[0]["utilization"] is None
    store.close()
