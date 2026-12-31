"""Protokoll der Änderungen der KI an Home Assistant („Haus“ → „Änderungen“): festhalten, vergleichen, zurücknehmen.

Festgehalten wird für Automationen, Skripte, Szenen, Dashboards, Dashboard-Ressourcen und Dateien unter ``www`` die Fassung
vorher und nachher; nachher wird dafür aus Home Assistant nachgelesen. Alles andere (Helfer, Bereiche, Register …) steht nur
als Eintrag in der Liste. Zurückgenommen wird nur, wenn die alte Fassung sicher bekannt ist: Ließ sie sich nicht lesen,
bleibt der Eintrag ohne „Zurücknehmen“, damit nie etwas gelöscht wird, das es vorher schon gab.
"""
from __future__ import annotations

import asyncio
import difflib
import json
import logging
import time
import zlib
from pathlib import Path
from typing import Any

from . import www_files
from .ha_client import HaApiError
from .ha_tools import decode_resource_url

log = logging.getLogger("copilot.changes")

KEEP = 200  # so viele Einträge bleiben
KEEP_BYTES = 40_000_000  # und höchstens so viel Platz (gepackt)
CONFIG_KINDS = ("automation", "script", "scene")
RESTORABLE = (*CONFIG_KINDS, "dashboard", "resource", "file")
MAX_DIFF_LINES = 1500


class ChangeError(Exception):
    """Zurücknehmen nicht möglich; ``code`` sagt der Oberfläche, warum."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


async def read_current(ha: Any, www: www_files.WwwFolder | None, kind: str, ident: str) -> Any:
    """Heutige Fassung oder ``None``, wenn es das Objekt nicht gibt. ``HaApiError``, wenn sich das nicht sagen lässt."""
    if kind in CONFIG_KINDS:
        try:
            return await ha.rest("GET", f"/config/{kind}/config/{ident}")
        except HaApiError as exc:
            if "HTTP 404" in str(exc):
                return None
            raise
    if kind == "dashboard":
        command: dict[str, Any] = {"type": "lovelace/config", "force": False}
        if ident:
            command["url_path"] = ident
        try:
            return await ha.call(command)
        except HaApiError as exc:
            if "config_not_found" in str(exc):
                return None
            raise
    if kind == "resource":
        for row in await ha.call({"type": "lovelace/resources"}) or []:
            if isinstance(row, dict) and str(row.get("id")) == ident:
                return {"url": row.get("url"), "type": row.get("type")}
        return None
    if kind == "file":
        if www is None:
            raise HaApiError("kein www-Ordner")
        try:
            data = await asyncio.to_thread(www.current, ident)
            return None if data is None else {"text": www_files.decode(data)}
        except (www_files.WwwError, OSError) as exc:
            raise HaApiError(str(exc)) from None
    raise HaApiError("unbekannte Art")


async def write_state(ha: Any, www: www_files.WwwFolder | None, kind: str, ident: str, target: Any, current: Any) -> str:
    """``target`` herstellen (``None`` = löschen). Liefert die Kennung danach (Ressourcen bekommen beim Anlegen eine neue)."""
    if kind in CONFIG_KINDS:
        if target is None:
            await ha.rest("DELETE", f"/config/{kind}/config/{ident}")
        else:
            await ha.rest("POST", f"/config/{kind}/config/{ident}", target)
        return ident
    if kind == "dashboard":
        command: dict[str, Any] = {"type": "lovelace/config/delete"} if target is None else {"type": "lovelace/config/save", "config": target}
        if ident:
            command["url_path"] = ident
        await ha.call(command)
        return ident
    if kind == "resource":
        if target is None:
            await ha.call({"type": "lovelace/resources/delete", "resource_id": ident})
        elif current is None:
            row = await ha.call({"type": "lovelace/resources/create", "res_type": target.get("type") or "module", "url": target.get("url")})
            return str((row or {}).get("id") or ident)
        else:
            await ha.call({"type": "lovelace/resources/update", "resource_id": ident, "res_type": target.get("type") or "module", "url": target.get("url")})
        return ident
    if kind == "file":
        if www is None:
            raise HaApiError("kein www-Ordner")
        expected = None if current is None else current["text"].encode("utf-8")
        try:
            if target is None:
                await asyncio.to_thread(www.delete, ident, expected)
            else:
                await asyncio.to_thread(www.write, ident, target["text"].encode("utf-8"), expected)
        except (www_files.WwwError, OSError) as exc:
            raise HaApiError(str(exc)) from None
        return ident
    raise HaApiError("unbekannte Art")


def _pack(value: Any) -> bytes | None:
    return None if value is None else zlib.compress(json.dumps(value, ensure_ascii=False).encode("utf-8"))


def _unpack(blob: bytes | None) -> Any:
    return None if blob is None else json.loads(zlib.decompress(blob).decode("utf-8"))


def _lines(kind: str, value: Any) -> list[str]:
    """Fassung als Zeilen für den Vergleich."""
    if value is None:
        return []
    if kind == "file":
        return str(value.get("text") or "").splitlines()
    if kind == "resource":
        decoded = decode_resource_url(str(value.get("url") or ""))
        head = [f"type: {value.get('type') or ''}"]
        return head + (decoded[1].splitlines() if decoded else [f"url: {value.get('url') or ''}"])
    return json.dumps(value, ensure_ascii=False, indent=2).splitlines()


def diff_lines(kind: str, before: Any, after: Any) -> tuple[list[str], bool]:
    """Unterschied als Zeilen mit ``+``, ``-``, Leerzeichen oder ``@``; der zweite Wert sagt, ob gekürzt wurde."""
    out = list(difflib.unified_diff(_lines(kind, before), _lines(kind, after), lineterm="", n=3))[2:]
    out = [("@" if line.startswith("@@") else line[:600]) for line in out]
    return out[:MAX_DIFF_LINES], len(out) > MAX_DIFF_LINES


class Journal:
    def __init__(self, store: Any, ha: Any, www_dir: Path | None = None) -> None:
        self.store = store
        self.ha = ha
        self.www_dir = www_dir
        self._lock = asyncio.Lock()

    @property
    def www(self) -> www_files.WwwFolder | None:
        return www_files.WwwFolder(self.www_dir) if self.www_dir and self.www_dir.is_dir() else None

    async def record(
        self, profile_id: str, actor: str, chat_id: str, *, kind: str, ident: str, name: str,
        before: Any = None, wanted: Any = None, before_known: bool = True,
    ) -> None:
        """Eine gelungene Änderung festhalten. Scheitert das, bleibt die Änderung trotzdem gültig."""
        try:
            after = wanted
            if kind in RESTORABLE:
                try:
                    after = await read_current(self.ha, self.www, kind, ident)
                except HaApiError:
                    pass
            action = "other"
            if kind in RESTORABLE:
                action = "deleted" if after is None else ("created" if before is None and before_known else "changed")
            self._add(
                profile_id=profile_id, actor=actor, chat_id=chat_id, kind=kind, action=action, ident=ident,
                name=name, before=before, after=after, undoable=kind in RESTORABLE and before_known,
            )
        except Exception:  # das Protokoll darf die Antwort nie abbrechen
            log.warning("Änderung ließ sich nicht protokollieren (%s %s)", kind, ident, exc_info=True)

    def _add(self, *, before: Any, after: Any, **row: Any) -> None:
        self.store.change_add(
            {**row, "ts": time.time(), "name": str(row["name"])[:200], "before": _pack(before), "after": _pack(after)},
            keep=KEEP, keep_bytes=KEEP_BYTES,
        )

    def entries(self) -> list[dict]:
        return self.store.change_list()

    def entry(self, change_id: int) -> dict:
        row = self.store.change_get(change_id)
        if row is None:
            raise ChangeError("missing")
        row["before"], row["after"] = _unpack(row["before"]), _unpack(row["after"])
        return row

    async def compare(self, change_id: int) -> dict:
        row = self.entry(change_id)
        kind, before, after = row["kind"], row["before"], row["after"]
        lines, cut = diff_lines(kind, before, after)
        result: dict[str, Any] = {"lines": lines, "cut": cut, "changed_since": None, "already": False}
        if kind in RESTORABLE:
            try:
                current = await read_current(self.ha, self.www, kind, row["ident"])
            except HaApiError:
                return result
            result["changed_since"] = current != after
            result["already"] = bool(row["undoable"]) and current == before
        return result

    async def undo(self, change_id: int, profile_id: str, actor: str, *, force: bool = False) -> None:
        """Die Fassung vor dem Eintrag wiederherstellen. Der heutige Stand wandert als neuer Eintrag ins Protokoll."""
        async with self._lock:
            row = self.entry(change_id)
            if not row["undoable"] or row["undone_at"]:
                raise ChangeError("not_undoable")
            kind, ident, before = row["kind"], row["ident"], row["before"]
            current = await read_current(self.ha, self.www, kind, ident)
            if current == before:
                self.store.change_undone(change_id, actor)
                return
            if current != row["after"] and not force:
                raise ChangeError("changed_since")
            new_ident = await write_state(self.ha, self.www, kind, ident, before, current)
            self.store.change_undone(change_id, actor)
            after = before
            try:
                after = await read_current(self.ha, self.www, kind, new_ident)
            except HaApiError:
                pass
            self._add(
                profile_id=profile_id, actor=actor, chat_id="", kind=kind, action="undo", ident=new_ident,
                name=row["name"], before=current, after=after, undoable=True,
            )
