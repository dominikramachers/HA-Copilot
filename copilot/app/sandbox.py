"""Werkzeug ``code_run``: kurze JavaScript-Programme der KI in der Sandbox ausführen (rechnen, Daten auswerten, prüfen).

Die Sandbox ist der Browser des Add-ons ohne Netzwerk, ohne Dateisystem und ohne Zugangsdaten (siehe ``browser.py``). Das
Programm bekommt nur die Dateien dieses Chats, die die KI ausdrücklich nennt, und kann Textdateien zum Herunterladen erzeugen.
"""
from __future__ import annotations

import asyncio
import io
from collections.abc import Callable
from typing import Any

from . import browser
from .db import Store
from .ha_tools import ToolError, ToolSpec
from .i18n import tr
from .outbox import MAX_PROFILE_BYTES, TEXT_TYPES, FileError, clean_name, file_kind, fileedit, media_type

MAX_RUNS_PER_ANSWER = 20
MAX_INPUT_CHARS = 3_000_000
MAX_CELLS = 200_000
MAX_RESULT_CHARS = browser.MAX_OUTPUT_CHARS

SANDBOX_NOTE = (
    "Rechnen und Auswerten: Zahlen, Summen, Zeiträume, Umrechnungen, Auswertungen von Tabellen und Protokollen und das Prüfen "
    "eigener Logik rechnest du nicht im Kopf, sondern mit code_run (JavaScript in einer abgeschotteten Sandbox). Nenne danach das "
    "Ergebnis, den Code nur, wenn die Person danach fragt."
)

TOOL_TEXT = (
    "JavaScript in einer abgeschotteten Sandbox ausführen (kein Netzwerk, kein Zugriff auf Home Assistant oder Dateien des Systems). "
    "Zum Rechnen, Auswerten von Daten und Testen von Logik. Gib Ergebnisse mit console.log aus oder mit return zurück; await ist erlaubt. "
    "Mit files gibst du Dateien dieses Chats hinein: Text liegt in files[\"name.csv\"], Excel in sheets[\"name.xlsx\"][\"Blattname\"] als Zeilen. "
    "csv(text) zerlegt CSV in Zeilen; save(\"ergebnis.csv\", text) erzeugt eine Datei zum Herunterladen. Ein Lauf merkt sich nichts vom vorigen."
)


def _sheets(data: bytes) -> dict[str, list[list[Any]]]:
    try:
        import openpyxl
    except ImportError:
        raise FileError("Excel-Dateien lassen sich hier nicht lesen (openpyxl fehlt).") from None
    try:
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise FileError("Die Excel-Datei lässt sich nicht öffnen.") from None
    out: dict[str, list[list[Any]]] = {}
    cells = 0
    try:
        for sheet in book.worksheets:
            rows: list[list[Any]] = []
            for row in sheet.iter_rows(values_only=True):
                cells += len(row)
                if cells > MAX_CELLS:
                    raise FileError(f"Die Excel-Datei ist zu groß für die Sandbox (höchstens {MAX_CELLS} Zellen).")
                rows.append([v if v is None or isinstance(v, (str, int, float, bool)) else v.isoformat() if hasattr(v, "isoformat") else str(v) for v in row])
            out[sheet.title] = rows
    finally:
        book.close()
    return out


def _text(name: str, data: bytes) -> str:
    """Inhalt einer Datei als Text: Text direkt, Word, PowerPoint und PDF über den Leser der Dateiwerkzeuge."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in ("docx", "pptx", "pdf"):
        return fileedit.read_file(file_kind(name), data, None)
    if b"\x00" in data[:4000]:
        raise FileError(f"„{name}“ ist keine Textdatei.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # CSV aus Excel unter Windows


class SandboxToolbox:
    """Code-Läufe einer Antwort."""

    def __init__(
        self,
        store: Store,
        profile_id: str,
        chat_id: str,
        *,
        record: Callable[[dict], None],
        next_id: Callable[[], int],
        keep_days: int,
        attachment: Callable[[str], bytes | None] | None = None,
        can_save: bool = True,
        run=None,
    ) -> None:
        self.store = store
        self.profile_id = profile_id
        self.chat_id = chat_id
        self._record = record
        self._next_id = next_id
        self.keep_days = keep_days
        self._attachment = attachment or (lambda name: None)
        self.can_save = can_save
        self._run = run or browser.run_script  # in Tests austauschbar
        self.runs = 0

    def _event(self, tid: int, label: str, status: str, kind: str, note: str = "", file: dict | None = None) -> None:
        event: dict[str, Any] = {"type": "tool", "id": tid, "label": label, "status": status, "kind": kind, "note": note}
        if file:
            event["file"] = file
        self._record(event)

    def _load(self, names: object) -> tuple[dict[str, str], dict[str, Any]]:
        if not names:
            return {}, {}
        if not isinstance(names, list) or len(names) > 10:
            raise FileError("files muss eine Liste mit höchstens 10 Dateinamen sein.")
        stored = {m["name"].lower(): m["name"] for m in self.store.outfile_list(self.profile_id, self.chat_id)}
        files: dict[str, str] = {}
        sheets: dict[str, Any] = {}
        total = 0
        for raw in names:
            name = str(raw).strip()
            data = self._attachment(name)
            if data is None and name.lower() in stored:
                data = self.store.outfile_bytes(self.profile_id, self.chat_id, stored[name.lower()])
            if data is None:
                have = ", ".join(sorted(stored.values())[:15]) or "keine"
                raise FileError(f"Die Datei „{name}“ gibt es in diesem Chat nicht. Vorhanden: {have}.")
            total += len(data)
            if total > MAX_INPUT_CHARS * 2:
                raise FileError("Die Dateien sind zusammen zu groß für die Sandbox.")
            if name.lower().endswith((".xlsx", ".xlsm")):
                sheets[name] = _sheets(data)
            else:
                files[name] = _text(name, data)
                if sum(len(v) for v in files.values()) > MAX_INPUT_CHARS:
                    raise FileError("Die Dateien sind zusammen zu groß für die Sandbox.")
        return files, sheets

    def _save(self, saved: dict) -> tuple[list[str], list[str]]:
        done: list[str] = []
        refused: list[str] = []
        for raw, content in list(saved.items()):
            if not self.can_save or len(done) >= browser.MAX_SAVED_FILES:
                refused.append(f"{raw}: zu viele Dateien")
                continue
            try:
                name = clean_name(str(raw))
                if name.rsplit(".", 1)[-1].lower() not in TEXT_TYPES and name != "Dockerfile":
                    raise FileError("nur Textdateien (csv, txt, json, md, …); Word, Excel und PDF erzeugst du mit file_create")
                data = str(content).encode("utf-8")
                if len(data) > browser.MAX_SAVED_CHARS:
                    raise FileError("zu groß")
                if self.store.outfile_usage(self.profile_id) >= MAX_PROFILE_BYTES:
                    raise FileError("der Speicher für erzeugte Dateien ist voll")
                meta = self.store.outfile_add(self.profile_id, self.chat_id, name, media_type(name), data, self.keep_days)
                if meta is None:
                    raise FileError("der Chat existiert nicht mehr")
            except ToolError as exc:
                refused.append(f"{raw}: {exc}")
                continue
            self._event(self._next_id(), tr("Datei erstellt: {name}", name=name), "ok", "file", file={"id": meta["id"], "name": name, "size": meta["size"]})
            done.append(name)
        return done, refused

    async def code_run(self, args: dict) -> str:
        title = " ".join(str(args.get("title") or "").split())[:60]
        label = tr("Code ausführen: {title}", title=title) if title else tr("Code ausführen")
        tid = self._next_id()
        kind = "file-read" if args.get("files") else "code"  # gelesene Dateien gelten als fremder Inhalt
        self._event(tid, label, "running", kind)
        try:
            if self.runs >= MAX_RUNS_PER_ANSWER:
                raise ToolError(f"Pro Antwort sind höchstens {MAX_RUNS_PER_ANSWER} Läufe möglich.")
            self.runs += 1
            files, sheets = await asyncio.to_thread(self._load, args.get("files"))
            try:
                timeout = int(args.get("timeout") or browser.SCRIPT_TIMEOUT)
            except (TypeError, ValueError):
                raise ToolError("timeout muss eine Zahl sein (Sekunden).") from None
            try:
                result = await self._run(str(args.get("code") or ""), files=files, sheets=sheets, timeout=timeout)
            except browser.BrowserError as exc:
                raise ToolError(str(exc)) from None
        except ToolError as exc:
            self._event(tid, label, "error", kind, str(exc)[:200])
            raise
        saved, refused = self._save(result.get("saved") or {})
        error = str(result.get("error") or "")
        self._event(tid, label, "error" if error else "ok", kind, error.splitlines()[0][:200] if error else "")
        parts = []
        output = "\n".join(str(line) for line in result.get("output") or [])
        if output:
            parts.append("Ausgabe:\n" + output[:MAX_RESULT_CHARS] + ("\n… (gekürzt)" if len(output) > MAX_RESULT_CHARS else ""))
        if result.get("result") is not None:
            parts.append("Rückgabe: " + str(result["result"])[:MAX_RESULT_CHARS])
        if error:
            parts.append("Fehler: " + error)
        if saved:
            parts.append("Als Datei zum Herunterladen unter deiner Antwort: " + ", ".join(saved) + ".")
        if refused:
            parts.append("Nicht gespeichert: " + "; ".join(refused))
        return "\n".join(parts) or "Das Programm lief ohne Ausgabe. Gib Ergebnisse mit console.log oder return aus."

    def specs(self) -> list[ToolSpec]:
        return [ToolSpec(
            "code_run", TOOL_TEXT,
            {"type": "object", "properties": {
                "code": {"type": "string", "description": "JavaScript; Ergebnisse mit console.log oder return"},
                "title": {"type": "string", "description": "Kurz, was berechnet wird (erscheint im Chat)"},
                "files": {"type": "array", "items": {"type": "string"}, "description": "Namen von Dateien dieses Chats, die das Programm braucht"},
                "timeout": {"type": "integer", "description": f"Sekunden, Standard {browser.SCRIPT_TIMEOUT}, höchstens {browser.SCRIPT_TIMEOUT_MAX}"},
            }, "required": ["code"]},
            self.code_run, "read",
        )]
