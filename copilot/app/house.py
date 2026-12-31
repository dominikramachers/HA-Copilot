"""Seite „Haus“: der Haus-Check.

Sieht regelmäßig und auf Knopfdruck nach, wo es in Home Assistant hakt, ganz ohne KI-Aufruf und nur mit lesenden Abfragen.
Das Ergebnis liegt als JSON in ``app_state``; die Texte dazu baut die Oberfläche (``static/house.js``), hier stehen nur
Fakten (Art, Name, Anzahl, Entitäten). „Ignorieren“ merkt sich die Kennung eines Befunds, dauerhaft oder befristet.
Neu dazugekommene Befunde meldet ``on_new`` (aufs Handy aller, die verwalten dürfen, siehe ``main.py``).

Verweise auf Entitäten, die es nicht gibt, sucht ``house_refs.py``.

* ``collect`` holt die Rohdaten, ``build_findings`` macht daraus Befunde (reine Funktion, gut testbar).
* ``HouseCheck`` verwaltet Lauf, Zeitplan, Ergebnis und die ignorierten Befunde.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from . import house_refs
from .db import Store
from .ha_client import HaApi, HaApiError
from .i18n import tr

log = logging.getLogger("copilot.house")

STATE_KEY = "house_check"
IGNORE_KEY = "house_ignored"
SEEN_KEY = "house_seen"
SEEN_SECONDS = 86400  # erst nach so langer Abwesenheit gilt ein Befund wieder als neu (wackelnde Geräte melden sich nicht ständig)
QUERY_TIMEOUT = 40.0
UNAVAILABLE_SECONDS = 1800  # erst was so lange fehlt, ist ein Befund (kurze Aussetzer und Neustarts zählen nicht)
BATTERY_LOW = 20
ENTITY_SAMPLE = 25
SEVERITIES = ("urgent", "check", "cleanup", "hint")
# Fällt davon etwas aus, ist es dringend
URGENT_DOMAINS = frozenset({"lock", "climate", "water_heater", "alarm_control_panel", "siren"})
URGENT_CLASSES = frozenset({"smoke", "moisture", "gas", "carbon_monoxide", "safety"})
# Handys der Familie sind oft weg oder leer; das ist kein Fehler im Haus
SKIP_PLATFORMS = frozenset({"mobile_app"})


def _stamp(value: Any) -> float:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _text(value: Any, limit: int = 120) -> str:
    """Namen aus Home Assistant sind fremde Texte: eine Zeile, begrenzt."""
    return " ".join(str(value or "").split())[:limit]


def _name(state: dict) -> str:
    return _text((state.get("attributes") or {}).get("friendly_name") or state.get("entity_id"))


def _finding(ident: str, kind: str, severity: str, name: str = "", **extra: Any) -> dict[str, Any]:
    return {"id": ident, "kind": kind, "severity": severity, "name": name, **extra}


def _is_urgent(state: dict) -> bool:
    domain = state["entity_id"].split(".", 1)[0]
    if domain in URGENT_DOMAINS:
        return True
    return domain == "binary_sensor" and (state.get("attributes") or {}).get("device_class") in URGENT_CLASSES


def build_findings(data: dict[str, Any], now: float) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Befunde und die Angaben für „In Ordnung“ aus den Rohdaten."""
    states = [s for s in data.get("states") or [] if isinstance(s, dict) and "." in str(s.get("entity_id"))]
    registry = {e["entity_id"]: e for e in data.get("entities") or [] if e.get("entity_id")}
    devices = {d["id"]: d for d in data.get("devices") or [] if d.get("id")}
    areas = {a["area_id"]: _text(a.get("name")) for a in data.get("areas") or [] if a.get("area_id")}

    total: dict[str, int] = defaultdict(int)
    gone: dict[str, list[dict]] = defaultdict(list)
    loose: dict[str, list[str]] = defaultdict(list)
    orphans: dict[str, list[str]] = defaultdict(list)
    out: list[dict[str, Any]] = []
    lowest: tuple[float, str] | None = None

    for state in states:
        eid = state["entity_id"]
        domain = eid.split(".", 1)[0]
        attrs = state.get("attributes") or {}
        reg = registry.get(eid) or {}
        platform = str(reg.get("platform") or "")
        device_id = str(reg.get("device_id") or "")
        unavailable = state.get("state") == "unavailable"
        # „restored“: Home Assistant kennt die Entität noch, aber keine Integration liefert sie mehr
        if unavailable and attrs.get("restored"):
            if now - _stamp(state.get("last_changed")) >= UNAVAILABLE_SECONDS:
                orphans[platform or domain].append(eid)
            continue
        if platform in SKIP_PLATFORMS:
            continue
        if device_id:
            total[device_id] += 1
        if unavailable:
            if now - _stamp(state.get("last_changed")) >= UNAVAILABLE_SECONDS:
                if device_id:
                    gone[device_id].append(state)
                else:
                    loose[platform or domain].append(eid)
            continue
        if attrs.get("device_class") == "battery":
            if domain == "sensor":
                try:
                    level = float(state.get("state"))
                except (TypeError, ValueError):
                    continue
                if lowest is None or level < lowest[0]:
                    lowest = (level, _name(state))
                if level < BATTERY_LOW:
                    out.append(_finding(f"battery:{eid}", "battery", "check", _name(state), level=round(level), entities=[eid]))
            elif domain == "binary_sensor" and state.get("state") == "on":
                out.append(_finding(f"battery:{eid}", "battery", "check", _name(state), level=None, entities=[eid]))

    for device_id, missing in gone.items():
        # Eine einzelne fehlende Entität an einem sonst gesunden Gerät ist meist Absicht oder Eigenart, kein Ausfall
        urgent = any(_is_urgent(s) for s in missing)
        if len(missing) < 2 and len(missing) < total[device_id] and not urgent:
            continue
        device = devices.get(device_id) or {}
        platforms = sorted({str((registry.get(s["entity_id"]) or {}).get("platform") or "") for s in missing} - {""})
        out.append(_finding(
            f"device:{device_id}", "device", "urgent" if urgent else "check",
            _text(device.get("name_by_user") or device.get("name")) or _name(missing[0]),
            count=len(missing), total=total[device_id], integration=", ".join(platforms),
            area=areas.get(device.get("area_id"), ""), entities=sorted(s["entity_id"] for s in missing)[:ENTITY_SAMPLE],
        ))

    for platform, ids in loose.items():
        out.append(_finding(f"loose:{platform}", "loose", "check", platform, count=len(ids), entities=sorted(ids)[:ENTITY_SAMPLE]))
    for platform, ids in orphans.items():
        out.append(_finding(f"orphan:{platform}", "orphan", "cleanup", platform, count=len(ids), entities=sorted(ids)[:ENTITY_SAMPLE]))

    # --- Automationen, deren letzter Lauf mit einem Fehler endete
    latest: dict[str, dict] = {}
    for trace in data.get("traces") or []:
        if not isinstance(trace, dict) or not trace.get("item_id"):
            continue
        key = str(trace["item_id"])
        started = _stamp((trace.get("timestamp") or {}).get("start"))
        if key not in latest or started >= latest[key]["_start"]:
            latest[key] = {**trace, "_start": started}
    automations = {
        str((s.get("attributes") or {}).get("id")): s for s in states
        if s["entity_id"].startswith("automation.") and (s.get("attributes") or {}).get("id")
    }
    for item_id, trace in latest.items():
        state = automations.get(item_id)
        if state is None or trace.get("script_execution") != "error":
            continue
        out.append(_finding(
            f"automation:{item_id}", "automation", "urgent", _name(state),
            error=_text(trace.get("error"), 300), when=int(trace["_start"]) or None, entities=[state["entity_id"]],
        ))

    # --- Verweise auf Entitäten, die es nicht gibt
    known = {s["entity_id"] for s in states} | set(registry)
    domains = house_refs.CORE_DOMAINS | {eid.split(".", 1)[0] for eid in known}
    parsed = [(item, house_refs.references(item.get("config"), domains)) for item in data.get("configs") or []]
    for _item, (_certain, _unsure, created) in parsed:
        known |= created
    for item, (certain, unsure, _created) in parsed:
        gone_refs, maybe = sorted(certain - known), sorted(unsure - known)
        if not gone_refs and not maybe:
            continue
        if not gone_refs:
            severity = "hint"  # nur in Vorlagen genannt: nie dringend
        else:
            severity = "urgent" if item["source"] == "automation" and item.get("active") else "check"
        out.append(_finding(
            f"ref:{item['source']}:{item['ident']}", "reference", severity, _text(item.get("name")), source=item["source"],
            count=len(gone_refs) + len(maybe), entities=gone_refs[:ENTITY_SAMPLE], unsure=maybe[:ENTITY_SAMPLE],
        ))

    # --- Reparaturen, die Home Assistant selbst meldet
    titles = data.get("issue_titles") or {}
    repairs = 0
    for issue in data.get("issues") or []:
        if not isinstance(issue, dict) or issue.get("ignored") or not issue.get("issue_id"):
            continue
        domain = str(issue.get("issue_domain") or issue.get("domain") or "")
        key = str(issue.get("translation_key") or issue["issue_id"])
        title = str(titles.get(f"component.{issue.get('domain')}.issues.{key}.title") or "")
        for name, value in (issue.get("translation_placeholders") or {}).items():
            title = title.replace("{" + str(name) + "}", str(value))
        repairs += 1
        severity = "urgent" if issue.get("severity") in ("critical", "error") else "hint"
        out.append(_finding(
            f"repair:{issue.get('domain')}:{issue['issue_id']}", "repair", severity, _text(title, 200) or _text(key),
            integration=_text(domain), entities=[],
        ))

    # --- Offene Updates
    updates = 0
    for state in states:
        if not state["entity_id"].startswith("update.") or state.get("state") != "on":
            continue
        attrs = state.get("attributes") or {}
        updates += 1
        latest_version = _text(attrs.get("latest_version"), 40)
        out.append(_finding(
            f"update:{state['entity_id']}:{latest_version}", "update", "hint", _text(attrs.get("title")) or _name(state),
            installed=_text(attrs.get("installed_version"), 40), latest=latest_version, entities=[state["entity_id"]],
        ))

    out.sort(key=lambda f: (SEVERITIES.index(f["severity"]), -int(f.get("count") or 0), f["name"].lower(), f["id"]))
    ok = {
        "battery_limit": BATTERY_LOW,
        "battery_lowest": {"level": round(lowest[0]), "name": lowest[1]} if lowest else None,
        "batteries": not any(f["kind"] == "battery" for f in out),
        "repairs": repairs == 0,
        "updates": updates == 0,
    }
    return out, ok


async def _try(ha: HaApi, command: dict, default: Any) -> tuple[Any, bool]:
    try:
        result = await ha.call(command, timeout=QUERY_TIMEOUT)
    except HaApiError as exc:
        log.info("Haus-Check: %s nicht abrufbar (%s)", command.get("type"), exc)
        return default, False
    return (default if result is None else result), True


async def collect(ha: HaApi, language: str) -> dict[str, Any]:
    """Rohdaten holen. Ohne Zustände und Entitätenregister gibt es kein Ergebnis; alles Übrige darf fehlen."""
    states = await ha.call({"type": "get_states"}, timeout=QUERY_TIMEOUT)
    entities = await ha.call({"type": "config/entity_registry/list"}, timeout=QUERY_TIMEOUT)
    if not isinstance(states, list) or not isinstance(entities, list):
        raise HaApiError("Haus-Check: keine Antwort")
    devices, devices_ok = await _try(ha, {"type": "config/device_registry/list"}, [])
    areas, _ = await _try(ha, {"type": "config/area_registry/list"}, [])
    traces, traces_ok = await _try(ha, {"type": "trace/list", "domain": "automation"}, [])
    issues, issues_ok = await _try(ha, {"type": "repairs/list_issues"}, {})
    issues = issues.get("issues") if isinstance(issues, dict) else []
    titles: dict[str, str] = {}
    if issues:
        found, _ = await _try(ha, {"type": "frontend/get_translations", "language": language, "category": "issues"}, {})
        titles = found.get("resources") or {} if isinstance(found, dict) else {}
    missing = [name for name, fine in (("devices", devices_ok), ("automations", traces_ok), ("repairs", issues_ok)) if not fine]
    configs, complete = await house_refs.load(ha, [s for s in states if isinstance(s, dict)], QUERY_TIMEOUT)
    if not complete:
        missing.append("references")
    return {
        "states": states, "entities": entities, "devices": devices, "areas": areas, "traces": traces,
        "issues": issues or [], "issue_titles": titles, "configs": configs, "missing": missing,
    }


def headline(f: dict[str, Any]) -> str:
    """Kurze Zeile zu einem Befund für die Meldung aufs Handy (die Oberfläche formuliert selbst, siehe ``house.js``)."""
    kind, name = f.get("kind"), f.get("name") or tr("Standard")
    if kind == "device":
        return tr("{name} nicht erreichbar", name=name)
    if kind == "loose":
        return tr("Entitäten ohne Gerät nicht erreichbar ({name})", name=name)
    if kind == "battery":
        return tr("Batterie schwach: {name}", name=name)
    if kind == "automation":
        return tr("Automation „{name}“ ist fehlgeschlagen", name=name)
    if kind == "update":
        return tr("Update verfügbar: {name}", name=name)
    if kind == "reference":
        return tr("Fehlende Entitäten in „{name}“", name=name)
    return str(name)


class HouseCheck:
    """Ein gemeinsamer Stand für beide Zugänge (Ingress und Domain)."""

    def __init__(self, store: Store, ha: HaApi, language: str = "de") -> None:
        self.store = store
        self.ha = ha
        self.language = language
        self._lock = asyncio.Lock()
        self._failed = False
        self._attempt = 0.0
        self.on_new: Callable[[list[dict[str, Any]]], Awaitable[None]] | None = None

    def _load(self, key: str) -> dict[str, Any]:
        try:
            value = json.loads(self.store.state_get(key) or "{}")
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}

    @property
    def checked_at(self) -> int | None:
        return self._load(STATE_KEY).get("checked_at")

    def due(self, hours: int, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        if self._failed and now - self._attempt < 900:
            return False
        checked = self.checked_at
        return checked is None or now - checked >= hours * 3600

    async def run(self) -> bool:
        """Einmal prüfen. Läuft schon eine Prüfung, wird nur auf ihr Ende gewartet."""
        if self._lock.locked():
            async with self._lock:
                return not self._failed
        async with self._lock:
            self._attempt = time.time()
            try:
                data = await collect(self.ha, self.language)
                findings, ok = build_findings(data, time.time())
            except HaApiError as exc:
                log.warning("Haus-Check nicht möglich: %s", exc)
                self._failed = True
                return False
            except Exception:
                log.warning("Haus-Check fehlgeschlagen", exc_info=True)
                self._failed = True
                return False
            self._failed = False
            self.store.state_set(STATE_KEY, json.dumps({
                "checked_at": int(time.time()), "findings": findings, "ok": ok, "missing": data["missing"],
            }, ensure_ascii=False))
            self._prune_ignored({f["id"] for f in findings})
            new = self.fresh(findings)
            if new and self.on_new is not None:
                try:
                    await self.on_new(new)
                except Exception:
                    log.warning("Haus-Check: Meldung nicht möglich", exc_info=True)
            return True

    def fresh(self, findings: list[dict[str, Any]], now: float | None = None) -> list[dict[str, Any]]:
        """Seit der letzten Prüfung neu dazugekommen (ohne Ignoriertes und reines Aufräumen). Die allererste Prüfung
        merkt sich nur den Bestand, damit nicht alles auf einmal gemeldet wird."""
        now = time.time() if now is None else now
        first = self.store.state_get(SEEN_KEY) is None
        saved = self._load(SEEN_KEY)
        last = saved.get("at") or 0
        present = {f["id"] for f in findings}
        # Bekannt bleibt, was beim letzten Lauf da war oder erst seit Kurzem fehlt (auch nach langer Pause des Add-ons)
        seen = {k: v for k, v in (saved.get("ids") or {}).items() if isinstance(v, int) and (v >= last or now - v < SEEN_SECONDS)}
        ignored = self._ignored()
        new = [f for f in findings if f["id"] not in seen and f["id"] not in ignored and f["severity"] != "cleanup"]
        seen.update(dict.fromkeys(present, int(now)))
        self.store.state_set(SEEN_KEY, json.dumps({"at": int(now), "ids": seen}))
        return [] if first else new

    # ------------------------------------------------------------ Ignorieren

    def _ignored(self) -> dict[str, int]:
        """Kennung → bis wann (Sekunden), 0 = dauerhaft. Abgelaufenes zählt nicht."""
        now = time.time()
        return {k: v for k, v in self._load(IGNORE_KEY).items() if isinstance(v, int) and (v == 0 or v > now)}

    def _prune_ignored(self, present: set[str]) -> None:
        """Ein behobenes Problem vergisst sein „Ignorieren“ nicht sofort, aber die Liste wächst nicht ewig."""
        ignored = self._ignored()
        if len(ignored) > 500:
            ignored = {k: v for k, v in ignored.items() if k in present}
        self.store.state_set(IGNORE_KEY, json.dumps(ignored))

    def ignore(self, ident: str, days: int = 0) -> bool:
        if not re.fullmatch(r"(device|loose|orphan|battery|automation|repair|update|ref):[^\x00-\x1f]{1,300}", ident):
            return False
        if ident not in {f["id"] for f in self._load(STATE_KEY).get("findings") or []}:
            return False
        ignored = self._ignored()
        ignored[ident] = int(time.time() + days * 86400) if days else 0
        self.store.state_set(IGNORE_KEY, json.dumps(ignored))
        return True

    def restore(self, ident: str) -> None:
        ignored = self._ignored()
        ignored.pop(ident, None)
        self.store.state_set(IGNORE_KEY, json.dumps(ignored))

    # ------------------------------------------------------------ Ergebnis

    def view(self) -> dict[str, Any]:
        saved = self._load(STATE_KEY)
        ignored = self._ignored()
        findings = [
            {**f, "ignored": f["id"] in ignored, "ignored_until": ignored.get(f["id"]) or None}
            for f in saved.get("findings") or []
        ]
        return {
            "checked_at": saved.get("checked_at"),
            "findings": findings,
            "ok": saved.get("ok") or {},
            "missing": saved.get("missing") or [],
            "failed": self._failed,
        }

    def open_count(self) -> int:
        return sum(1 for f in self.view()["findings"] if not f["ignored"])
