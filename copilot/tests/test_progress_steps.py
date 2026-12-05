"""Zwischenstände (ab 0.70.1): Jeder Schritt der KI kennt seine Stelle im Text, der Chat zeigt Text und Schrittzeilen abwechselnd."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app.backend import EFFICIENCY_RULES, PROGRESS_RULES, compose_system
from app.main import Run

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"


def tool(run, tid, status="ok", kind="read", label="Licht lesen"):
    run.push({"type": "tool", "id": tid, "label": label, "status": status, "kind": kind, "note": ""})


# ----------------------------------------------------------------- Server: Stelle im Text je Schritt

def test_each_step_knows_where_in_the_text_it_began():
    run = Run(("adm01", "1"), "frage", False)
    tool(run, 1, "running")
    run.push({"type": "delta", "text": "Der Hub ist fertig. "})
    tool(run, 1, "ok")  # Statuswechsel: die Stelle bleibt die des Beginns
    tool(run, 2, "running", "write")
    run.push({"type": "delta", "text": "Jetzt prüfe ich es."})
    tool(run, 3, "running")
    assert [(a["label"], a["at"]) for a in run.action_log()] == [("Licht lesen", 0), ("Licht lesen", 20), ("Licht lesen", 20 + 19)]
    sent = [e for e in run.events if e["type"] == "tool"]
    assert [e["at"] for e in sent] == [0, 0, 20, 39]  # auch die Ereignisse für den Browser tragen die Stelle


def test_position_counts_like_javascript_in_utf16_units():
    run = Run(("adm01", "1"), "frage", False)
    run.push({"type": "delta", "text": "Fertig 🎉 "})  # das Emoji zählt in JavaScript als zwei Einheiten
    tool(run, 1, "running")
    assert run.actions[1]["at"] == len("Fertig ") + 2 + 1


def test_questions_keep_their_own_position():
    run = Run(("adm01", "1"), "frage", False)
    run.push({"type": "delta", "text": "abc"})
    run.push({"type": "tool", "id": 1, "label": "Rückfrage", "status": "ok", "kind": "question", "note": "", "question": [{"question": "?", "answer": "a"}], "at": 1})
    assert run.actions[1]["at"] == 1


# ----------------------------------------------------------------- Anweisung

def test_progress_rule_replaces_the_ban_on_interim_reports():
    assert "Zwischenbericht" not in EFFICIENCY_RULES
    for system in (compose_system(None, "", tools=True), compose_system(None, "", web=True)):
        assert PROGRESS_RULES in system
    assert PROGRESS_RULES not in compose_system(None, "")
    assert "kurze Sätze" in PROGRESS_RULES and "nach jedem einzelnen Werkzeugaufruf" in PROGRESS_RULES  # nicht nach jedem Aufruf, spart Token


# ----------------------------------------------------------------- Oberfläche (flowOf in app.js)

pytestmark_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js nicht installiert")


def flow(text, actions):
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    parts = [re.search(r"const isStep = .*?;\n", source).group(0), re.search(r"const stepFlow = .*?;\n", source).group(0), re.search(r"function flowOf\(.*?\n}\n", source, re.S).group(0)]
    script = "".join(parts) + f"const text = {json.dumps(text)}; const actions = {json.dumps(actions)};\n" + """
console.log(JSON.stringify({ steps: stepFlow(actions), entries: flowOf(actions, text).map((e) => ({ type: e.type, at: e.at, n: e.items ? e.items.length : 0 })) }));
"""
    return json.loads(subprocess.run([shutil.which("node"), "-e", script], capture_output=True, text=True, check=True).stdout)


def act(at, kind="read", status="ok", **more):
    return {"label": "x", "kind": kind, "status": status, "note": "", "at": at, **more}


@pytestmark_node
def test_steps_and_text_alternate():
    text = "Hub fertig. Jetzt die Oberfläche. Ein Test meckert."
    out = flow(text, [act(0), act(0), act(12), act(12, "write"), act(34)])
    assert out["entries"] == [{"type": "steps", "at": 0, "n": 2}, {"type": "steps", "at": 12, "n": 2}, {"type": "steps", "at": 34, "n": 1}]


@pytestmark_node
def test_only_whitespace_between_steps_is_not_an_interim_report():
    out = flow("\n\n", [act(0), act(2)])
    assert out["entries"] == [{"type": "steps", "at": 0, "n": 2}]


@pytestmark_node
def test_older_answers_without_position_keep_the_single_line():
    out = flow("Antwort", [{"label": "x", "kind": "read", "status": "ok", "note": ""}])
    assert out == {"steps": False, "entries": []}


@pytestmark_node
def test_positions_are_kept_inside_the_text_and_questions_stay_in_order():
    q = {"label": "Rückfrage", "kind": "question", "status": "ok", "note": "", "at": 5, "question": [{"question": "?", "answer": "ja"}]}
    out = flow("kurz", [act(0), q, act(999)])  # 999 liegt hinter dem Text und wird auf dessen Ende gesetzt
    assert [(e["type"], e["at"]) for e in out["entries"]] == [("steps", 0), ("question", 4), ("steps", 4)]


@pytestmark_node
def test_memory_notes_and_artifacts_do_not_make_a_step_line():
    out = flow("Text", [act(0, "memory"), act(0, "artifact"), act(0, "model")])
    assert out == {"steps": False, "entries": []}
