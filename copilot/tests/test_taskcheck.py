"""Auftragstreue (0.69.5): Aufgabenliste mit Abschlussprüfung, Vorrangregeln im Prompt, Router, Schritt-Einzelheiten."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from app import autoroute
from app.backend import FAITHFUL_RULES, SYSTEM_PROMPT, compose_system
from app.ha_practice import NOTE, TOPICS, guide
from app.ha_tools import ToolError
from app.taskcheck import MAX_REPROMPTS, StopGuard, TaskState, TaskToolbox
from test_ha_tools import Asker, FakeHa, box, tool
from test_openai_backend import FakeOpenAI, answer, call, collect, spec


def run(coro):
    return asyncio.run(coro)


def toolbox():
    events = []
    state = TaskState()
    n = iter(range(1, 100))
    tb = TaskToolbox(state, events.append, lambda: next(n))
    return state, tb.specs()[0].handler, events


def test_list_lifecycle_and_evidence_is_required():
    state, task, events = toolbox()
    out = run(task({"action": "set", "items": [{"text": "Baum realistisch", "check": "SVG im Stil der Vitrine"}, "Vitrine nicht fett"]}))
    assert "[ ] 1. Baum realistisch" in out and "Noch offen: 2" in out
    with pytest.raises(ToolError, match="evidence"):
        run(task({"action": "done", "id": 1}))
    with pytest.raises(ToolError, match="passt zu keinem"):
        run(task({"action": "done", "id": 9, "evidence": "nachgelesen und geprüft"}))
    assert "Noch offen: 1" in run(task({"action": "done", "id": 1, "evidence": "Ressource nachgelesen, Funktion vorhanden"}))
    with pytest.raises(ToolError, match="reason"):
        run(task({"action": "skip", "id": 2}))
    out = run(task({"action": "skip", "id": 2, "reason": "Schriftgewicht liegt in fremder Karte"}))
    assert "Alles abgehakt" in out and "nicht wie verlangt" in out and "[–] 2." in out
    assert state.open_items() == [] and [e["label"] for e in events][-1].endswith("2 von 2 erledigt")
    with pytest.raises(ToolError, match="schon in Arbeit"):
        run(task({"action": "set", "items": ["neu"]}))
    assert "[ ] 3. noch einer" in run(task({"action": "add", "items": ["noch einer"]}))


def test_limits_and_bad_input():
    _, task, _ = toolbox()
    with pytest.raises(ToolError, match="items"):
        run(task({"action": "set"}))
    with pytest.raises(ToolError, match="Höchstens"):
        run(task({"action": "set", "items": [f"p{i}" for i in range(20)]}))
    with pytest.raises(ToolError, match="action"):
        run(task({"action": "nope"}))
    assert "leer" in run(task({"action": "show"}))


def test_reminder_comes_at_most_twice_then_the_leftover_is_reported():
    state, task, _ = toolbox()
    assert state.reminder() is None  # ohne Liste nie
    run(task({"action": "set", "items": ["A", "B"]}))
    run(task({"action": "done", "id": 1, "evidence": "geprüft: A ist da"}))
    first = state.reminder()
    listing = first.split("offen:")[1].split("Setze jeden")[0]
    assert first and "2. B" in listing and "1. A" not in listing
    assert state.reminder() and MAX_REPROMPTS == 2
    assert state.reminder() is None  # danach lässt der Stop-Haken die KI enden
    assert "Nicht abgeschlossen" in state.leftover_note() and "B" in state.leftover_note()
    run(task({"action": "skip", "id": 2, "reason": "geht nicht anders"}))
    assert state.leftover_note() == ""


def block_use(call_id, name):
    return SimpleNamespace(id=call_id, name=name, input={})


def block_result(call_id, text, error):
    return SimpleNamespace(tool_use_id=call_id, content=text, is_error=error)


def test_stop_guard_retries_a_vanished_tool_once_and_logs(caplog):
    guard = StopGuard(None, ["ha_resources", "task_list"])
    guard.observe([block_use("1", "mcp__ki__ha_resources")])
    guard.observe([block_result("1", "Error: No such tool available: mcp__ki__ha_resources", True)])
    assert "als nicht vorhanden gemeldet" in caplog.text
    hint = guard.reminder()
    assert hint and "ha_resources" in hint and "noch einmal" in hint
    assert guard.reminder() is None  # genau einmal
    # ein Werkzeug, das es nie gab, zählt nicht
    guard.observe([block_use("2", "mcp__ki__gibt_es_nicht"), block_result("2", "No such tool available", True)])
    assert guard.reminder() is None


def test_stop_guard_forgets_a_tool_that_works_again_and_combines_with_tasks():
    state = TaskState()
    state.items = [{"id": 1, "text": "A", "check": "", "status": "offen", "note": ""}]
    guard = StopGuard(state, ["ha_resources"])
    guard.observe([block_use("1", "mcp__ki__ha_resources"), block_result("1", "No such tool available", True)])
    guard.observe([block_use("2", "mcp__ki__ha_resources"), block_result("2", "ok", False)])
    text = guard.reminder()
    assert text and "nicht vorhanden" not in text and "Aufgabenliste" in text


def test_prompt_carries_the_precedence_and_faithfulness_rules():
    text = compose_system(None, tools=True)
    assert text.startswith(SYSTEM_PROMPT.split(" Du hast")[0][:40]) and FAITHFUL_RULES in text
    for must in ("aktuelle Nachricht der Person", "nicht wie verlangt umgesetzt", "Rate nie", "Quelltext", "anzukündigen"):
        assert must in FAITHFUL_RULES
    full = compose_system("Projekt-Regel", personal="Persönlich", tools=True)
    assert full.index(FAITHFUL_RULES) < full.index("Persönlich") < full.index("Projekt-Regel")
    assert "aktuelle Nachricht geht beiden vor" in full


def test_router_never_calls_multi_part_short_tasks_light():
    light = autoroute.level_for("Mach das Licht aus.")
    assert light == autoroute.LIGHT
    for text in ("Mach das Licht aus. Danach stell die Heizung auf 21.", "1. Licht aus\n2. Heizung runter", "Schalte das Licht aus und außerdem die Heizung runter"):
        assert autoroute.level_for(text) != autoroute.LIGHT


def test_ha_practice_note_and_guide():
    assert "Erst lesen, dann ändern" in NOTE and "ha_guide" in NOTE
    assert set(TOPICS) >= {"allgemein", "dashboards", "ressourcen", "automationen", "entitaeten"}
    assert "mdi-Symbol" in guide("dashboards") and "Themen:" in guide("unbekannt")
    tb = box(FakeHa(), "write")
    assert "ha_guide" in {s.name for s in tb.specs()}
    assert "Erst lesen" in run(tool(tb, "ha_guide")({"topic": "allgemein"})) or "Lies zuerst" in run(tool(tb, "ha_guide")({"topic": "allgemein"}))
    assert "ha_guide" not in {s.name for s in box(FakeHa(), "execute").specs()}


def test_tool_events_carry_the_request_as_detail():
    ha = FakeHa()
    tb = box(ha, "write", asker=Asker("allow"))
    run(tool(tb, "ha_search_entities")({"query": "küche", "limit": 3}))
    shown = [e for e in tb.events if e.get("detail")]
    assert shown and json.loads(shown[-1]["detail"]) == {"query": "küche", "limit": 3}
    run(tool(tb, "ha_save_config")({"kind": "automation", "id": "a1", "config": {"alias": "Neu"}}))
    assert any("Neu" in e.get("detail", "") for e in tb.events if e["kind"] == "write")


def test_openai_loop_reminds_about_open_tasks_and_stops_after_two():
    state = TaskState()
    state.items = [{"id": 1, "text": "Punkt A", "check": "", "status": "offen", "note": ""}]
    fake = FakeOpenAI(answer("fertig"), answer("immer noch fertig"), answer("wirklich fertig"))
    text = run(collect(fake.backend(), [], "x", "low", tools=[spec()], tasks=state))
    assert len(fake.requests) == 3  # zwei Erinnerungen, dann Schluss
    nudge = fake.requests[1]["input"][-1]
    assert nudge["role"] == "user" and "Punkt A" in nudge["content"][0]["text"]
    assert text.endswith("_Nicht abgeschlossen laut Aufgabenliste: Punkt A_") or "Nicht abgeschlossen" in text
    # ohne offene Punkte kommt keine Erinnerung
    done = TaskState()
    fake = FakeOpenAI(answer("fertig"))
    run(collect(fake.backend(), [], "x", "low", tools=[spec()], tasks=done))
    assert len(fake.requests) == 1
