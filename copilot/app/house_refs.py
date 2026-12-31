"""Verweise in Automationen, Skripten, Szenen und Dashboards: was wird benutzt, und was davon gibt es nicht (mehr)?

``load`` holt die Konfigurationen (nur lesend). ``references`` liest daraus die genannten Entitäten: sicher genannt
(Felder wie ``entity_id``) oder nur in einer Vorlage (Jinja, Karten-JavaScript), wo sich nicht sicher sagen lässt,
ob sie wirklich gebraucht werden. ``used`` fasst für den Update-Berater zusammen, welche Aktionen, Auslöser und
Karten die Installation benutzt (nur Namen, keine Werte).
"""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from .ha_client import HaApi, HaApiError

log = logging.getLogger("copilot.house")

PARALLEL = 4
MAX_DEPTH = 40
# Auch Domänen, zu denen es gerade keine einzige Entität gibt, sind Verweise
CORE_DOMAINS = frozenset((
    "alarm_control_panel automation binary_sensor button calendar camera climate counter cover date datetime device_tracker "
    "event fan group humidifier image input_boolean input_button input_datetime input_number input_select input_text "
    "lawn_mower light lock media_player notify number person remote scene script select sensor siren sun switch text time "
    "timer todo update vacuum valve water_heater weather zone"
).split())
_ENTITY = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
_KEYS = frozenset({"entity_id", "entity", "entities", "camera_image"})
_SUFFIXES = ("_entity", "_entity_id", "_entities")
_TEMPLATE = ("{{", "{%", "[[[")
_IN_TEMPLATE = (
    re.compile(r"\b(?:states|is_state|state_attr|is_state_attr|has_value|state_translated)\(\s*['\"]([a-z0-9_]+\.[a-z0-9_]+)['\"]"),
    re.compile(r"\bstates\[\s*['\"]([a-z0-9_]+\.[a-z0-9_]+)['\"]\s*\]"),
    re.compile(r"\bstates\.((?!sensor\b)[a-z_]+\.[a-z0-9_]+|sensor\.[a-z0-9_]+)"),
)


def _is_key(key: str) -> bool:
    return key in _KEYS or key.endswith(_SUFFIXES)


def references(config: Any, domains: frozenset[str] | set[str]) -> tuple[set[str], set[str], set[str]]:
    """(sicher genannt, nur in Vorlagen genannt, von der Konfiguration selbst erzeugt)."""
    certain: set[str] = set()
    unsure: set[str] = set()
    created: set[str] = set()

    def add(value: str) -> None:
        for part in value.split(","):
            part = part.strip()
            if _ENTITY.fullmatch(part) and part.split(".", 1)[0] in domains:
                certain.add(part)

    def walk(value: Any, listed: bool, depth: int) -> None:
        if depth > MAX_DEPTH:
            return
        if isinstance(value, str):
            if any(mark in value for mark in _TEMPLATE):
                for pattern in _IN_TEMPLATE:
                    unsure.update(found for found in pattern.findall(value) if found.split(".", 1)[0] in domains)
            elif listed:
                add(value)
        elif isinstance(value, list):
            for item in value:
                walk(item, listed, depth + 1)
        elif isinstance(value, dict):
            # ``scene.create`` und ``group.set`` legen zur Laufzeit an, was danach benutzt wird
            for key, prefix in (("scene_id", "scene."), ("object_id", "group.")):
                if isinstance(value.get(key), str):
                    created.add(prefix + value[key])
            for key, item in value.items():
                key = str(key)
                if key == "exclude":  # Filter wie „alles außer …“: ein fehlender Eintrag schadet nicht
                    continue
                if listed and _ENTITY.fullmatch(key):  # Szenen: {"light.flur": "on"}
                    add(key)
                walk(item, _is_key(key), depth + 1)

    walk(config, False, 0)
    return certain, unsure - certain, created


def used(items: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Was die Installation benutzt: Aktionen, Auslöser, Bedingungen und Kartenarten (nur Namen)."""
    found: dict[str, set[str]] = {"actions": set(), "triggers": set(), "conditions": set(), "cards": set()}
    name = re.compile(r"[a-z0-9_.:/-]{1,80}")

    def put(kind: str, value: Any) -> None:
        if isinstance(value, str) and name.fullmatch(value):
            found[kind].add(value)

    def walk(value: Any, source: str, depth: int) -> None:
        if depth > MAX_DEPTH:
            return
        if isinstance(value, list):
            for item in value:
                walk(item, source, depth + 1)
        elif isinstance(value, dict):
            if source == "dashboard":
                put("cards", value.get("type"))
                put("actions", value.get("perform_action") or value.get("service"))
            else:
                put("actions", value.get("action") or value.get("service"))
                put("triggers", value.get("trigger") or value.get("platform"))
                put("conditions", value.get("condition"))
            for item in value.values():
                walk(item, source, depth + 1)

    for item in items:
        walk(item.get("config"), item["source"], 0)
    return {kind: sorted(values) for kind, values in found.items()}


async def load(ha: HaApi, states: list[dict], timeout: float = 40.0) -> tuple[list[dict[str, Any]], bool]:
    """Alle Konfigurationen holen; der zweite Wert ist ``False``, wenn etwas davon nicht abrufbar war."""
    gate = asyncio.Semaphore(PARALLEL)
    complete = True

    async def get(command: dict) -> Any:
        nonlocal complete
        async with gate:
            try:
                return await ha.call(command, timeout=timeout)
            except HaApiError as exc:
                # nicht vorhanden heißt: nichts zu prüfen (etwa ein automatisch erzeugtes Dashboard)
                if "config_not_found" not in str(exc) and "not_found" not in str(exc):
                    complete = False
                    log.info("Haus-Check: %s nicht abrufbar (%s)", command.get("type"), exc)
                return None

    async def entity(source: str, state: dict) -> dict | None:
        eid = state["entity_id"]
        result = await get({"type": f"{source}/config", "entity_id": eid})
        config = result.get("config") if isinstance(result, dict) else None
        if not isinstance(config, dict):
            return None
        label = (state.get("attributes") or {}).get("friendly_name") or eid
        return {"source": source, "ident": eid, "name": str(label), "active": state.get("state") != "off", "config": config}

    async def dashboard(url_path: str | None, title: str) -> dict | None:
        config = await get({"type": "lovelace/config", **({"url_path": url_path} if url_path else {})})
        if not isinstance(config, dict):
            return None
        return {"source": "dashboard", "ident": url_path or "lovelace", "name": title, "active": True, "config": config}

    jobs = []
    for state in states:
        source = str(state.get("entity_id") or "").partition(".")[0]
        if source in ("automation", "script") and not (state.get("attributes") or {}).get("restored"):
            jobs.append(entity(source, state))
    listed = await get({"type": "lovelace/dashboards/list"})
    boards = [b for b in listed or [] if isinstance(b, dict) and b.get("url_path")]
    jobs.append(dashboard(None, ""))
    jobs += [dashboard(str(b["url_path"]), str(b.get("title") or b["url_path"])) for b in boards]
    items = [item for item in await asyncio.gather(*jobs) if item]
    # Heißt ein Dashboard selbst „lovelace“, kam das Standard-Dashboard sonst doppelt vor
    if any(b["url_path"] == "lovelace" for b in boards):
        items = [i for i in items if not (i["source"] == "dashboard" and i["ident"] == "lovelace" and not i["name"])]
    for state in states:
        eid = str(state.get("entity_id") or "")
        attrs = state.get("attributes") or {}
        if eid.startswith("scene.") and isinstance(attrs.get("entity_id"), list):
            items.append({
                "source": "scene", "ident": eid, "name": str(attrs.get("friendly_name") or eid), "active": True,
                "config": {"entity_id": attrs["entity_id"]},
            })
    return items, complete
