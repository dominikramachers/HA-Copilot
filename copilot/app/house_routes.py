"""Schnittstelle der Seite „Haus“.

Zugriffsstufen (``main.house_level``): ``off`` sieht nichts, ``view`` sieht die Befunde und darf neu prüfen, ``manage``
darf zusätzlich ignorieren und beheben lassen. Beheben selbst läuft im Chat und braucht dort ``ha_access: write``.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from .config import Profile, Settings
from .house import HouseCheck
from .i18n import tr
from .ratelimit import RateLimiter


class IgnoreBody(BaseModel):
    id: str = Field(min_length=3, max_length=320)
    ignore: bool = True
    days: int = Field(default=0, ge=0, le=365)  # 0 = dauerhaft


def register_house_routes(
    app: FastAPI, settings: Settings, house: HouseCheck | None, current_profile: Callable[..., Profile],
    write_guard: Callable[..., None], level_of: Callable[[Profile], Awaitable[str]], ha_level: Callable[[Profile], str],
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

    async def me(profile: Profile) -> dict:
        level = await level_of(profile)
        return {"house": level != "off", "house_open": house.open_count() if level != "off" else 0}

    return me
