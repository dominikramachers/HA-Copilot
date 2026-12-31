"""Schnittstelle der Seite „Haus“.

Zugriffsstufen (``main.house_level``): ``off`` sieht nichts, ``view`` sieht die Befunde und darf neu prüfen, ``manage``
darf zusätzlich ignorieren und beheben lassen. Beheben selbst läuft im Chat und braucht dort ``ha_access: write``.

Reiter „Updates“ (``house_updates.py``): Ergebnisse sehen alle mit Zugriff, prüfen lassen (kostet Kontingent) nur ``manage``.

Reiter „Änderungen“ (``changes.py``): Die Liste sieht, wer die Seite sehen darf. Den Inhalt einer Änderung (Konfiguration,
Code) sieht nur, wer ihn auch im Chat lesen dürfte (``ha_access: write``); zurücknehmen braucht zusätzlich ``manage``.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from .changes import ChangeError, Journal
from .config import Profile, Settings
from .ha_client import HaApiError
from .backend import BackendError
from .house import HouseCheck
from .house_updates import AdviceError, UpdateAdvisor
from .i18n import tr
from .ratelimit import RateLimiter


class UndoBody(BaseModel):
    force: bool = False  # auch dann, wenn seither jemand anderes daran gearbeitet hat


class AdviceBody(BaseModel):
    entity_id: str = Field(pattern=r"^update\.[a-z0-9_]{1,200}$")


class IgnoreBody(BaseModel):
    id: str = Field(min_length=3, max_length=320)
    ignore: bool = True
    days: int = Field(default=0, ge=0, le=365)  # 0 = dauerhaft


def register_house_routes(
    app: FastAPI, settings: Settings, house: HouseCheck | None, current_profile: Callable[..., Profile],
    write_guard: Callable[..., None], level_of: Callable[[Profile], Awaitable[str]], ha_level: Callable[[Profile], str],
    journal: Journal | None = None, advisor: UpdateAdvisor | None = None,
    ask_ai: Callable[[Profile, str, str], Awaitable[str]] | None = None,
) -> Callable[[Profile], Awaitable[dict]]:
    """Routen anlegen; liefert die Funktion für die Angaben in ``/api/me``."""
    check_limit = RateLimiter(6, 300)  # „Jetzt prüfen“ nicht im Sekundentakt

    async def need(profile: Profile, manage: bool = False) -> str:
        level = await level_of(profile)
        if level == "off" or (manage and level != "manage"):
            raise HTTPException(status_code=403, detail=tr("Die Seite „Haus“ ist für dich nicht freigeschaltet."))
        return level

    async def answer(profile: Profile, level: str) -> dict:
        ha = ha_level(profile)
        return {
            **house.view(),
            "level": level,
            "interval_hours": settings.house_check_hours,
            "can_explain": ha != "none",
            "can_fix": level == "manage" and ha == "write",
        }

    @app.get("/api/house")
    async def house_overview(profile: Profile = Depends(current_profile)) -> dict:
        level = await need(profile)
        if house.checked_at is None and check_limit.allow(profile.id):
            await house.run()
        return await answer(profile, level)

    @app.post("/api/house/check", dependencies=[Depends(write_guard)])
    async def house_check(profile: Profile = Depends(current_profile)) -> dict:
        level = await need(profile)
        if not check_limit.allow(profile.id):
            raise HTTPException(status_code=429, detail=tr("Gerade zu viele Anfragen, bitte kurz warten"))
        if not await house.run():
            raise HTTPException(status_code=502, detail=tr("Home Assistant ist gerade nicht erreichbar."))
        return await answer(profile, level)

    @app.post("/api/house/ignore", dependencies=[Depends(write_guard)])
    async def house_ignore(body: IgnoreBody, profile: Profile = Depends(current_profile)) -> dict:
        level = await need(profile, manage=True)
        if not body.ignore:
            house.restore(body.id)
        elif not house.ignore(body.id, body.days):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return await answer(profile, level)

    async def update_list(profile: Profile, level: str) -> dict:
        try:
            updates = await advisor.overview() if advisor else []
        except HaApiError:
            raise HTTPException(status_code=502, detail=tr("Home Assistant ist gerade nicht erreichbar.")) from None
        return {"updates": updates, "level": level, "can_check": level == "manage", "can_explain": ha_level(profile) != "none"}

    @app.get("/api/house/updates")
    async def house_updates(profile: Profile = Depends(current_profile)) -> dict:
        return await update_list(profile, await need(profile))

    @app.post("/api/house/updates/check", dependencies=[Depends(write_guard)])
    async def house_update_check(body: AdviceBody, profile: Profile = Depends(current_profile)) -> dict:
        level = await need(profile, manage=True)
        if advisor is None or ask_ai is None:
            raise HTTPException(status_code=502, detail=tr("Home Assistant ist gerade nicht erreichbar."))
        if not check_limit.allow(f"advice:{profile.id}"):
            raise HTTPException(status_code=429, detail=tr("Gerade zu viele Anfragen, bitte kurz warten"))
        try:
            await advisor.check(body.entity_id, lambda system, prompt: ask_ai(profile, system, prompt), profile.label)
        except AdviceError as exc:
            if exc.code == "missing":
                raise HTTPException(status_code=404, detail=tr("Nicht gefunden")) from None
            raise HTTPException(status_code=502, detail=tr("Die KI hat keine verwertbare Einschätzung geliefert. Versuch es noch einmal.")) from None
        except BackendError as exc:
            raise HTTPException(status_code=502, detail=exc.user_message) from None
        except TimeoutError:
            raise HTTPException(status_code=504, detail=tr("Die Prüfung hat zu lange gedauert.")) from None
        except HaApiError:
            raise HTTPException(status_code=502, detail=tr("Home Assistant ist gerade nicht erreichbar.")) from None
        return await update_list(profile, level)

    def change_list(profile: Profile, level: str) -> dict:
        writes = ha_level(profile) == "write"
        entries = []
        for row in journal.entries() if journal else []:
            mine = row["profile_id"] == profile.id
            entries.append({
                **{k: row[k] for k in ("id", "ts", "actor", "kind", "action", "name", "undone_at", "undone_by")},
                "undoable": bool(row["undoable"]), "mine": mine, "chat_id": row["chat_id"] if mine else "",
            })
        return {"changes": entries, "level": level, "can_compare": writes, "can_undo": writes and level == "manage"}

    async def need_write(profile: Profile, manage: bool = False) -> str:
        level = await need(profile, manage)
        if journal is None or ha_level(profile) != "write":
            raise HTTPException(status_code=403, detail=tr("Dafür brauchst du Schreibrechte in Home Assistant."))
        return level

    def failed(exc: ChangeError) -> HTTPException:
        if exc.code == "missing":
            return HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return HTTPException(status_code=409, detail=tr("Diese Änderung lässt sich nicht zurücknehmen."))

    @app.get("/api/house/changes")
    async def house_changes(profile: Profile = Depends(current_profile)) -> dict:
        return change_list(profile, await need(profile))

    @app.get("/api/house/changes/{change_id}")
    async def house_compare(change_id: int, profile: Profile = Depends(current_profile)) -> dict:
        await need_write(profile)
        try:
            return await journal.compare(change_id)
        except ChangeError as exc:
            raise failed(exc) from None

    @app.post("/api/house/changes/{change_id}/undo", dependencies=[Depends(write_guard)])
    async def house_undo(change_id: int, body: UndoBody, profile: Profile = Depends(current_profile)) -> dict:
        level = await need_write(profile, manage=True)
        try:
            await journal.undo(change_id, profile.id, profile.label, force=body.force)
        except ChangeError as exc:
            if exc.code == "changed_since":
                return {"changed_since": True}
            raise failed(exc) from None
        except HaApiError:
            raise HTTPException(status_code=502, detail=tr("Home Assistant hat das Zurücknehmen nicht angenommen. Es wurde nichts geändert.")) from None
        return change_list(profile, level)

    async def me(profile: Profile) -> dict:
        level = await level_of(profile)
        return {"house": level != "off", "house_open": house.open_count() if level != "off" else 0}

    return me
