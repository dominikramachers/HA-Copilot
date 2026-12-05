"""Sparsamer mit Token (0.70.0): stabiler Anfang der Anfrage, Uhrzeit an der Nachricht, weniger Werkzeugrunden."""
import asyncio

import pytest

from app.backend import BLOCKS_INTRO, EFFICIENCY_RULES, build_blocks, compose_system, message_stamp
from app.context_tools import ContextToolbox
from app.taskcheck import TASKS_NOTE, TaskState, TaskToolbox
from app.ha_tools import ToolError


def turns(count):
    """Ein Gespräch aus ``count`` Austauschen, so wie der Server es der KI vorlegt (mit Uhrzeit je Nachricht)."""
    history = []
    for i in range(count):
        history.append({"role": "user", "content": f"Frage {i}", "at": f"2026-12-05T1{i}:05:00+00:00"})
        history.append({"role": "assistant", "content": f"Antwort {i}", "at": f"2026-12-05T1{i}:06:00+00:00"})
    return history


def test_each_request_starts_with_the_blocks_of_the_previous_one():
    """Das ist, was Anthropic als wiederverwendbaren Anfang erkennt: die nächste Anfrage beginnt mit genau den Blöcken der vorigen."""
    previous = build_blocks(turns(2), "Frage 2", at="2026-12-05T12:05:00+00:00")
    following = build_blocks(turns(3), "Frage 3", at="2026-12-05T13:05:00+00:00")
    assert following[: len(previous)] == previous
    assert following[len(previous):] == ["[Assistent]\nAntwort 2", following[-1]] and following[-1].endswith("Frage 3")


def test_first_message_has_the_same_shape_as_later_history():
    first = build_blocks([], "Hallo", at="2026-12-05T10:05:00+00:00")
    later = build_blocks(turns(1)[:0] + [{"role": "user", "content": "Hallo", "at": "2026-12-05T10:05:00+00:00"},
                                         {"role": "assistant", "content": "Hi", "at": None}], "Weiter", at="2026-12-05T10:09:00+00:00")
    assert first[0] == BLOCKS_INTRO and later[: len(first)] == first


def test_time_stands_at_the_user_message_not_in_the_system_text():
    blocks = build_blocks([], "Wie spät?", at="2026-12-05T12:34:00+00:00")
    assert blocks[-1].startswith("[Nutzer · ") and ":" in blocks[-1].split("]")[0]
    assert message_stamp("kaputt") == "" and message_stamp(None) == ""


def test_system_text_is_the_same_a_minute_later(store):
    from datetime import datetime

    counter = iter(range(1, 99))
    box = ContextToolbox(
        store, "dora", "Dora", project_id=None, chat_id="", memory_enabled=True, household_write=True,
        force_confirm=False, ask=None, record=lambda e: None, next_id=lambda: next(counter),
    )
    one = box.note(["Dora"], "read", False, now=datetime(2026, 12, 5, 14, 5))
    two = box.note(["Dora"], "read", False, now=datetime(2026, 12, 5, 14, 6))
    assert one == two and "14:05" not in one
    three = box.note(["Dora"], "read", False, now=datetime(2026, 12, 6, 14, 6))
    assert three != one  # ein neuer Tag ändert sie (einmal am Tag)


def test_summary_and_truncation_stay_in_front():
    long = [{"role": "user", "content": "x" * 100_000}, {"role": "assistant", "content": "y" * 100_000}]
    blocks = build_blocks([{"role": "summary", "content": "Früher ging es um Licht."}, *long], "neu")
    assert blocks[1].startswith("Zusammenfassung") and any("gekürzt" in b for b in blocks)
    assert sum(len(b) for b in blocks) < 130_000


def test_efficiency_rules_only_with_tools():
    assert EFFICIENCY_RULES in compose_system(None, "", tools=True)
    assert EFFICIENCY_RULES in compose_system(None, "", web=True)
    assert EFFICIENCY_RULES not in compose_system(None, "")


# ----------------------------------------------------------------- mehrere Punkte in einem Aufruf abhaken

def toolbox():
    state = TaskState()
    events = []
    box = TaskToolbox(state, events.append, iter(range(1, 99)).__next__)
    return state, events, box.specs()[0].handler


def run(coro):
    return asyncio.run(coro)


def test_update_closes_several_points_in_one_call():
    state, events, call = toolbox()
    run(call({"action": "set", "items": [{"text": "A"}, {"text": "B"}, {"text": "C"}]}))
    out = run(call({"action": "update", "updates": [
        {"id": 1, "status": "done", "evidence": "nachgelesen: passt"},
        {"id": 2, "status": "done", "evidence": "ausgeführt, Ergebnis geprüft"},
        {"id": 3, "status": "skip", "reason": "geht nicht anders"},
    ]}))
    assert not state.open_items() and [i["status"] for i in state.items] == ["erledigt", "erledigt", "nicht umgesetzt"]
    assert "Alles abgehakt" in out
    assert len(events) == 2  # Anlegen und ein einziges Abhaken


def test_update_is_all_or_nothing():
    state, _, call = toolbox()
    run(call({"action": "set", "items": [{"text": "A"}, {"text": "B"}]}))
    with pytest.raises(ToolError, match="evidence"):
        run(call({"action": "update", "updates": [
            {"id": 1, "status": "done", "evidence": "nachgelesen: passt"},
            {"id": 2, "status": "done", "evidence": "ok"},
        ]}))
    assert [i["status"] for i in state.items] == ["offen", "offen"]  # der erste Punkt wurde nicht halb übernommen
    with pytest.raises(ToolError, match="updates"):
        run(call({"action": "update"}))
    with pytest.raises(ToolError, match="status"):
        run(call({"action": "update", "updates": [{"id": 1, "status": "fertig"}]}))
    with pytest.raises(ToolError, match="id"):
        run(call({"action": "update", "updates": [{"id": 9, "status": "skip", "reason": "gibt es nicht"}]}))


def test_note_tells_the_ai_about_batching():
    assert "action=update" in TASKS_NOTE and len(TASKS_NOTE) < 1400
