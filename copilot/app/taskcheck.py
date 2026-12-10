"""Aufgabenliste mit Abschlussprüfung (ab 0.69.5): Die KI hält fest, was die Person verlangt hat, und darf erst aufhören,
wenn jeder Punkt erledigt oder offen als „nicht umgesetzt“ begründet ist.

Zwei Teile:

* ``TaskToolbox``: das Werkzeug ``task_list`` (Liste anlegen, Punkte abhaken oder begründet überspringen).
* ``TaskState``: der Stand einer Antwort. Will die KI mit offenen Punkten enden, gibt ``reminder()`` einen Hinweis zurück,
  den der Stop-Haken (Claude) bzw. die Antwortschleife (OpenAI) der KI noch einmal vorlegt, höchstens zweimal. Danach wird
  ehrlich vermerkt, was offen blieb, statt es still zu verschweigen.

Alle Texte stammen von der KI, werden begrenzt und nur als Text angezeigt.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any

from .ha_tools import ToolError, ToolSpec
from .i18n import tr

MAX_ITEMS = 15
TEXT_CHARS = 220
NOTE_CHARS = 300
MAX_REPROMPTS = 2

OPEN, DONE, SKIPPED = "offen", "erledigt", "nicht umgesetzt"

TASKS_NOTE = (
    "Aufträge mit mehreren Punkten führst du mit task_list ab: Legst die Person zwei oder mehr Wünsche, Bedingungen oder Änderungen vor, "
    "oder soll etwas Bestehendes verändert werden, legst du zuerst die Liste an (action=set). Jeder genannte Punkt wird ein eigener Eintrag, "
    "in den Worten der Person, mit einem prüfbaren Kriterium (check). Streiche oder verschmelze nichts und füge nichts hinzu, was nicht verlangt war. "
    "Hake Punkte erst ab, nachdem du das Ergebnis nachgesehen hast (nachgelesen, ausgeführt, gezählt), und schreibe in evidence, was du geprüft hast. "
    "Mehrere Punkte hakst du in einem einzigen Aufruf ab (action=update, updates mit id und status done oder skip), nicht einzeln. "
    "Kannst du einen Punkt nicht wie verlangt umsetzen, sagst du das der Person vorher oder berichtest es am Ende und markierst ihn mit skip samt Grund; "
    "eine Ersatzlösung zählt nicht als erledigt. Du endest erst, wenn kein Punkt mehr offen ist. Für einfache Fragen und Einzelaufgaben brauchst du keine Liste."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["set", "add", "done", "skip", "update", "show"]},
        "items": {
            "type": "array",
            "description": "Für set/add: die Punkte, wie die Person sie verlangt hat.",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Der Punkt in den Worten der Person."},
                    "check": {"type": "string", "description": "Woran man erkennt, dass er erfüllt ist (prüfbar)."},
                },
                "required": ["text"],
            },
        },
        "id": {"type": "integer", "description": "Für done/skip: Nummer des Punktes."},
        "evidence": {"type": "string", "description": "Für done: was du geprüft hast (kurz, konkret)."},
        "reason": {"type": "string", "description": "Für skip: warum er nicht wie verlangt umgesetzt wurde."},
        "updates": {
            "type": "array",
            "description": "Für update: mehrere Punkte auf einmal abhaken oder überspringen.",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "status": {"type": "string", "enum": ["done", "skip"]},
                    "evidence": {"type": "string", "description": "Bei done: was du geprüft hast."},
                    "reason": {"type": "string", "description": "Bei skip: Grund."},
                },
                "required": ["id", "status"],
            },
        },
    },
    "required": ["action"],
}

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", _CONTROL.sub(" ", value)).strip()[:limit]


class TaskState:
    """Die Liste einer Antwort und wie oft die KI schon an offene Punkte erinnert wurde."""

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self.reprompts = 0

    @property
    def active(self) -> bool:
        return bool(self.items)

    def open_items(self) -> list[dict[str, Any]]:
        return [i for i in self.items if i["status"] == OPEN]

    def skipped_items(self) -> list[dict[str, Any]]:
        return [i for i in self.items if i["status"] == SKIPPED]

    def render(self) -> str:
        marks = {OPEN: "[ ]", DONE: "[x]", SKIPPED: "[–]"}
        lines = []
        for item in self.items:
            line = f"{marks[item['status']]} {item['id']}. {item['text']}"
            if item["check"]:
                line += f" (Kriterium: {item['check']})"
            if item["status"] == SKIPPED and item["note"]:
                line += f" – nicht umgesetzt: {item['note']}"
            lines.append(line)
        return "\n".join(lines)

    def reminder(self) -> str | None:
        """Hinweis an die KI, wenn sie mit offenen Punkten enden will (höchstens ``MAX_REPROMPTS``-mal), sonst ``None``."""
        pending = self.open_items()
        if not pending or self.reprompts >= MAX_REPROMPTS:
            return None
        self.reprompts += 1
        listing = "\n".join(f"- {i['id']}. {i['text']}" + (f" (Kriterium: {i['check']})" if i["check"] else "") for i in pending)
        return (
            "Du willst abschließen, aber diese Punkte der Aufgabenliste sind noch offen:\n" + listing + "\n"
            "Setze jeden um und hake ihn mit task_list action=done ab, nachdem du das Ergebnis geprüft hast. Geht ein Punkt nicht wie verlangt, "
            "markiere ihn mit action=skip und nenne den Grund, und sag der Person in deiner Antwort ausdrücklich, dass er nicht wie verlangt umgesetzt wurde. "
            "Ersetze nichts durch etwas anderes, ohne es zu sagen."
        )

    def leftover_note(self) -> str:
        """Ehrlicher Zusatz unter der Antwort, wenn Punkte offen geblieben sind."""
        pending = self.open_items()
        if not pending:
            return ""
        return "\n\n" + tr("_Nicht abgeschlossen laut Aufgabenliste: {items}_", items="; ".join(i["text"] for i in pending))


class TaskToolbox:
    """Werkzeug ``task_list``."""

    def __init__(self, state: TaskState, record: Callable[[dict], None], next_id: Callable[[], int]) -> None:
        self.state = state
        self._record = record
        self._next_id = next_id

    def specs(self) -> list[ToolSpec]:
        return [ToolSpec(
            "task_list",
            "Aufgabenliste für Aufträge mit mehreren Punkten: set/add (Punkte mit Prüfkriterium anlegen), done (Punkt abhaken, mit evidence), "
            "skip (Punkt begründet als nicht umgesetzt markieren), update (mehrere Punkte in einem Aufruf abhaken oder überspringen), show. "
            "Du darfst erst enden, wenn nichts mehr offen ist.",
            SCHEMA,
            self._run,
        )]

    def _event(self) -> None:
        total = len(self.state.items)
        closed = total - len(self.state.open_items())
        self._record({
            "type": "tool", "id": self._next_id(), "kind": "read", "status": "ok", "note": "",
            "label": tr("Aufgabenliste: {done} von {total} erledigt", done=closed, total=total),
        })

    def _parse(self, args: dict) -> list[dict[str, Any]]:
        raw = args.get("items")
        if not isinstance(raw, list) or not raw:
            raise ToolError("items fehlt: gib die Punkte als Liste mit text (und check) an.")
        out = []
        for number, entry in enumerate(raw, 1):
            if isinstance(entry, str):
                entry = {"text": entry}
            text = _text(entry.get("text") if isinstance(entry, dict) else None, TEXT_CHARS)
            if not text:
                raise ToolError(f"Punkt {number}: text fehlt.")
            out.append({"text": text, "check": _text(entry.get("check"), TEXT_CHARS)})
        return out

    async def _run(self, args: dict[str, Any]) -> str:
        action = str(args.get("action") or "")
        state = self.state
        if action in ("set", "add"):
            new = self._parse(args)
            if action == "set":
                if any(i["status"] != OPEN for i in state.items):
                    raise ToolError("Die Liste ist schon in Arbeit; ergänze mit action=add statt sie zu ersetzen.")
                state.items = []
            if len(state.items) + len(new) > MAX_ITEMS:
                raise ToolError(f"Höchstens {MAX_ITEMS} Punkte; fasse zusammengehörige Punkte nicht zusammen, aber lass Nebensächliches weg.")
            for entry in new:
                state.items.append({"id": len(state.items) + 1, **entry, "status": OPEN, "note": ""})
        elif action in ("done", "skip", "update"):
            if action == "update":
                raw = args.get("updates")
                if not isinstance(raw, list) or not raw:
                    raise ToolError("updates fehlt: gib die Punkte als Liste mit id, status (done oder skip) und evidence bzw. reason an.")
                changes = [(e.get("status") if isinstance(e, dict) else None, e) for e in raw]
            else:
                changes = [(action, args)]
            checked = []  # erst alles prüfen, dann übernehmen: ein Fehler lässt die Liste unverändert
            for status, entry in changes:
                ident = entry.get("id") if isinstance(entry, dict) else None
                item = next((i for i in state.items if i["id"] == ident), None) if isinstance(ident, int) and not isinstance(ident, bool) else None
                if item is None:
                    raise ToolError("id passt zu keinem Punkt der Liste (action=show zeigt sie).")
                if status == "done":
                    evidence = _text(entry.get("evidence"), NOTE_CHARS)
                    if len(evidence) < 8:
                        raise ToolError(f"Punkt {ident}: evidence fehlt: schreibe kurz und konkret, was du geprüft hast (z. B. nachgelesen, ausgeführt, gezählt).")
                    checked.append((item, DONE, evidence))
                elif status == "skip":
                    reason = _text(entry.get("reason"), NOTE_CHARS)
                    if len(reason) < 5:
                        raise ToolError(f"Punkt {ident}: reason fehlt: nenne den Grund, warum der Punkt nicht wie verlangt umgesetzt wurde.")
                    checked.append((item, SKIPPED, reason))
                else:
                    raise ToolError(f"Punkt {ident}: status muss done oder skip sein.")
            for item, status, note in checked:
                item.update(status=status, note=note)
        elif action != "show":
            raise ToolError("action muss set, add, done, skip, update oder show sein.")
        if action != "show" or state.items:
            self._event()
        if not state.items:
            return "Die Liste ist leer. Lege sie mit action=set an."
        left = len(state.open_items())
        tail = "Alles abgehakt. Sag der Person kurz, was umgesetzt wurde" + (" und was nicht wie verlangt." if state.skipped_items() else ".") if not left else f"Noch offen: {left}."
        return state.render() + "\n" + tail


class StopGuard:
    """Prüft, bevor die KI aufhört: offene Punkte der Aufgabenliste und ein „verschwundenes“ Werkzeug.

    Meldet das Claude-Programm für ein angebotenes Werkzeug „No such tool available“ (kommt vor, wenn die Verbindung zum
    Werkzeugserver kurz hakt), bekommt die KI genau einmal den Hinweis, es noch einmal aufzurufen; der Vorfall steht im Protokoll.
    """

    NO_SUCH_TOOL = "no such tool available"

    def __init__(self, tasks: TaskState | None, offered: list[str], deferred: dict[str, list[str]] | None = None) -> None:
        self.tasks = tasks
        self.offered = {f"mcp__ki__{n}": n for n in offered}
        for server, names in (deferred or {}).items():  # erst bei Bedarf geladene Werkzeuge liegen auf eigenen Servern
            self.offered.update({f"mcp__{server}__{n}": n for n in names})
        self.calls: dict[str, str] = {}  # tool_use_id -> vollständiger Werkzeugname
        self.vanished: dict[str, str] = {}  # vollständiger Name -> Kurzname (noch ohne späteren Erfolg)
        self.retried = False

    def observe(self, blocks: Any) -> None:
        """Blöcke einer Nachricht ansehen: Aufrufe merken, Fehler „No such tool“ für angebotene Werkzeuge erkennen."""
        if not isinstance(blocks, list):
            return
        for block in blocks:
            name, call_id = getattr(block, "name", None), getattr(block, "id", None)
            if isinstance(name, str) and isinstance(call_id, str):
                self.calls[call_id] = name
                continue
            result_id = getattr(block, "tool_use_id", None)
            if not isinstance(result_id, str) or result_id not in self.calls:
                continue
            full = self.calls[result_id]
            content = getattr(block, "content", "")
            text = content if isinstance(content, str) else " ".join(str(c.get("text", "")) if isinstance(c, dict) else str(c) for c in content or [])
            if getattr(block, "is_error", False) and self.NO_SUCH_TOOL in text.lower() and full in self.offered:
                self.vanished[full] = self.offered[full]
                logging.getLogger("copilot.backend").warning("Werkzeug %s als nicht vorhanden gemeldet, obwohl es angeboten wird", self.offered[full])
            elif not getattr(block, "is_error", False):
                self.vanished.pop(full, None)

    def reminder(self) -> str | None:
        parts: list[str] = []
        if self.vanished and not self.retried:
            self.retried = True
            names = ", ".join(sorted(self.vanished.values()))
            parts.append(
                f"Das Werkzeug {names} ist eben als „nicht vorhanden“ gemeldet worden, obwohl es bereitsteht (kurzer technischer Aussetzer). "
                "Rufe es jetzt noch einmal auf und mach damit weiter; gib die Aufgabe nicht auf und ersetze es nicht durch etwas anderes."
            )
            self.vanished.clear()
        if self.tasks is not None:
            note = self.tasks.reminder()
            if note:
                parts.append(note)
        return "\n\n".join(parts) or None
