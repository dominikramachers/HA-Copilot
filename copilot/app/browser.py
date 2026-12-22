"""Eigener Browser im Add-on: eine Seite rendern und als Bild festhalten, damit die KI ihr Ergebnis ansehen kann.

Chromium läuft headless und wird nur für die Dauer einer Aufnahme gestartet (kein Dauerprozess, kein Speicher im Leerlauf).
Gesteuert wird er über das DevTools-Protokoll auf einer lokalen WebSocket-Verbindung; dafür braucht es keine weitere Bibliothek
als ``websockets``, die das Add-on ohnehin hat.

Sicherheit (die Seite stammt von der KI und kann Skripte enthalten):

* Das Netzwerk ist für die Seite gesperrt: DNS-Auflösung ist abgeschaltet, und jede Anfrage außer ``data:``/``about:`` wird abgelehnt.
  Es gibt also weder Abfragen an Home Assistant noch ins Internet.
* Eigenes, leeres Profilverzeichnis je Aufnahme, das danach gelöscht wird.
* Zeitlimit für den ganzen Vorgang, Größenlimit für Seite und Bild; der Prozess wird in jedem Fall beendet.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

log = logging.getLogger("copilot.browser")

CANDIDATES = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome")
MAX_HTML_BYTES = 1_500_000
MAX_HEIGHT = 6000
MIN_SIZE, MAX_WIDTH = 200, 2400
START_TIMEOUT = 20
START_ATTEMPTS = 2  # auf langsamer Hardware meldet sich der erste Start manchmal nicht rechtzeitig
TOTAL_TIMEOUT = 65  # reicht für zwei Startversuche und die Aufnahme
SETTLE_SECONDS = 0.6  # kurze Pause nach dem Laden: Schriften, Animationen und Skripte setzen sich

SIZES = {  # Bildschirm -> (Breite, Höhe, mobil)
    "desktop": (1280, 800, False),
    "tablet": (1024, 768, False),
    "phone": (390, 844, True),
}


class BrowserError(ValueError):
    """Aufnahme nicht möglich (Meldung geht an die KI)."""


def chrome_path() -> str | None:
    override = os.environ.get("COPILOT_CHROME")
    if override and Path(override).exists():
        return override
    for name in CANDIDATES:
        found = shutil.which(name)
        if found:
            return found
    return None


def available() -> bool:
    return chrome_path() is not None


class _Cdp:
    """Minimaler DevTools-Client: Befehle mit Antwort, Ereignisse in einer Warteschlange."""

    def __init__(self, ws: Any) -> None:
        self.ws = ws
        self._next = 0
        self._waiting: dict[int, asyncio.Future] = {}
        self.events: asyncio.Queue = asyncio.Queue()
        self._reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for raw in self.ws:
                msg = json.loads(raw)
                if "id" in msg:
                    fut = self._waiting.pop(msg["id"], None)
                    if fut and not fut.done():
                        if "error" in msg:
                            fut.set_exception(BrowserError(f"Browser-Fehler: {msg['error'].get('message', msg['error'])}"))
                        else:
                            fut.set_result(msg.get("result", {}))
                else:
                    self.events.put_nowait(msg)
        except Exception:  # Verbindung weg: wartende Befehle freigeben
            pass
        finally:
            for fut in self._waiting.values():
                if not fut.done():
                    fut.set_exception(BrowserError("Der Browser wurde unerwartet beendet."))
            self._waiting.clear()

    async def call(self, method: str, params: dict | None = None, session: str | None = None) -> dict:
        self._next += 1
        ident = self._next
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._waiting[ident] = fut
        msg: dict[str, Any] = {"id": ident, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        await self.ws.send(json.dumps(msg))
        return await fut

    async def close(self) -> None:
        self._reader.cancel()
        with contextlib.suppress(Exception):
            await self.ws.close()


async def _kill(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(proc.wait(), 5)


async def _debug_url(profile: Path, proc: asyncio.subprocess.Process) -> str:
    """Adresse der DevTools-Verbindung: Chromium schreibt sie nach dem Start in DevToolsActivePort."""
    port_file = profile / "DevToolsActivePort"
    for _ in range(START_TIMEOUT * 20):
        if proc.returncode is not None:
            raise BrowserError("Der Browser ließ sich nicht starten (er hat sich sofort beendet).")
        if port_file.exists():
            lines = port_file.read_text().splitlines()
            if len(lines) >= 2:
                return f"ws://127.0.0.1:{lines[0].strip()}{lines[1].strip()}"
        await asyncio.sleep(0.05)
    raise BrowserError("Der Browser hat sich nicht rechtzeitig gemeldet.")


def _check_args(html: str, device: str, width: int | None, height: int | None, full_page: bool) -> tuple[int, int, bool]:
    if not html.strip():
        raise BrowserError("Die Seite ist leer.")
    if len(html.encode("utf-8")) > MAX_HTML_BYTES:
        raise BrowserError(f"Die Seite ist zu groß für eine Aufnahme (höchstens {MAX_HTML_BYTES // 1000} KB).")
    if device not in SIZES:
        raise BrowserError("device muss desktop, tablet oder phone sein.")
    base_w, base_h, mobile = SIZES[device]
    w = int(width) if width else base_w
    h = int(height) if height else base_h
    if not MIN_SIZE <= w <= MAX_WIDTH or not MIN_SIZE <= h <= MAX_HEIGHT:
        raise BrowserError(f"width muss zwischen {MIN_SIZE} und {MAX_WIDTH} liegen, height zwischen {MIN_SIZE} und {MAX_HEIGHT}.")
    return w, h, mobile


async def screenshot(html: str, *, device: str = "desktop", width: int | None = None, height: int | None = None, full_page: bool = False,
                     dark: bool = False, wait_ms: int = 0) -> tuple[bytes, dict]:
    """Seite (vollständiges HTML) rendern: ``(PNG-Bytes, Infos)``. Wirft ``BrowserError`` mit einer Meldung für die KI."""
    w, h, mobile = _check_args(html, device, width, height, full_page)
    exe = chrome_path()
    if not exe:
        raise BrowserError(
            "In diesem Add-on ist kein Browser installiert, deshalb kann ich die Seite nicht ansehen. "
            "Prüfe den Quelltext sorgfältig und sage der Person ehrlich, dass du das Ergebnis nicht gesehen hast."
        )
    try:
        return await asyncio.wait_for(_run(exe, html, w, h, mobile, full_page, dark, max(0, min(int(wait_ms or 0), 5000))), TOTAL_TIMEOUT)
    except asyncio.TimeoutError:
        raise BrowserError("Die Aufnahme hat zu lange gedauert (Endlosschleife im Skript?). Vereinfache die Seite.") from None


async def _run(exe: str, html: str, w: int, h: int, mobile: bool, full_page: bool, dark: bool, wait_ms: int) -> tuple[bytes, dict]:
    profile = Path(tempfile.mkdtemp(prefix="copilot-browser-"))
    proc: asyncio.subprocess.Process | None = None
    cdp: _Cdp | None = None
    try:
        args = [
            exe, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--hide-scrollbars", "--mute-audio",
            "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
            "--disable-sync", "--disable-component-update", "--disable-default-apps", "--disable-features=Translate,MediaRouter",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",  # kein DNS: nichts erreicht das Netz
            "--proxy-server=127.0.0.1:9", "--proxy-bypass-list=<-loopback>",
            "--remote-debugging-port=0", "--force-color-profile=srgb",
        ]
        for attempt in range(1, START_ATTEMPTS + 1):
            data_dir = profile / str(attempt)  # je Versuch ein frisches Profil
            proc = await asyncio.create_subprocess_exec(
                *args, f"--user-data-dir={data_dir}", "about:blank", stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
            )
            try:
                url = await _debug_url(data_dir, proc)
                break
            except BrowserError as exc:
                if attempt == START_ATTEMPTS:
                    raise
                log.warning("Browser-Start fehlgeschlagen, neuer Versuch: %s", exc)
                await _kill(proc)
        from websockets.asyncio.client import connect
        ws = await connect(url, max_size=64 * 1024 * 1024, open_timeout=START_TIMEOUT)
        cdp = _Cdp(ws)

        target = await cdp.call("Target.createTarget", {"url": "about:blank"})
        attached = await cdp.call("Target.attachToTarget", {"targetId": target["targetId"], "flatten": True})
        sid = attached["sessionId"]
        for domain in ("Page.enable", "Runtime.enable", "Log.enable"):
            await cdp.call(domain, session=sid)
        # Jede Anfrage außer data:/about:/blob: ablehnen (zusätzlich zur gesperrten Namensauflösung)
        await cdp.call("Fetch.enable", {"patterns": [{"urlPattern": "*"}]}, session=sid)
        await cdp.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": mobile}, session=sid)
        if dark:
            await cdp.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "dark"}]}, session=sid)
        frame = (await cdp.call("Page.getFrameTree", session=sid))["frameTree"]["frame"]["id"]
        await cdp.call("Page.setDocumentContent", {"frameId": frame, "html": html}, session=sid)

        problems: list[str] = []
        blocked = 0
        loaded = False
        deadline = asyncio.get_running_loop().time() + 15
        while not loaded and asyncio.get_running_loop().time() < deadline:
            try:
                event = await asyncio.wait_for(cdp.events.get(), timeout=0.3)
            except asyncio.TimeoutError:
                loaded = await _ready(cdp, sid)
                continue
            blocked += await _handle(cdp, sid, event, problems)
            if event.get("method") in ("Page.loadEventFired", "Page.lifecycleEvent") and await _ready(cdp, sid):
                loaded = True
        await asyncio.sleep(SETTLE_SECONDS + wait_ms / 1000)
        while not cdp.events.empty():
            blocked += await _handle(cdp, sid, cdp.events.get_nowait(), problems)

        clip = None
        info: dict[str, Any] = {"width": w, "height": h}
        if full_page:
            metrics = await cdp.call("Page.getLayoutMetrics", session=sid)
            content = metrics.get("cssContentSize") or metrics.get("contentSize") or {"width": w, "height": h}
            total = int(content["height"])
            info["page_height"] = total
            shown = max(h, min(total, MAX_HEIGHT))
            info["cut"] = total > MAX_HEIGHT
            if shown > h:
                await cdp.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": shown, "deviceScaleFactor": 1, "mobile": mobile}, session=sid)
                await asyncio.sleep(0.2)
            info["height"] = shown
            clip = {"x": 0, "y": 0, "width": w, "height": shown, "scale": 1}
        shot = await cdp.call("Page.captureScreenshot", {"format": "png", **({"clip": clip} if clip else {})}, session=sid)
        data = base64.b64decode(shot["data"])
        info["problems"] = problems[:8]
        info["blocked_requests"] = blocked
        return data, info
    finally:
        if cdp is not None:
            await cdp.close()
        if proc is not None:
            await _kill(proc)
        shutil.rmtree(profile, ignore_errors=True)


async def _ready(cdp: _Cdp, sid: str) -> bool:
    try:
        result = await cdp.call("Runtime.evaluate", {"expression": "document.readyState", "returnByValue": True}, session=sid)
    except BrowserError:
        return False
    return result.get("result", {}).get("value") == "complete"


async def _handle(cdp: _Cdp, sid: str, event: dict, problems: list[str]) -> int:
    """Ereignis verarbeiten: fremde Anfragen ablehnen (Rückgabe 1), Fehler der Seite für die KI sammeln."""
    method = event.get("method")
    params = event.get("params", {})
    if method == "Fetch.requestPaused":
        request_url = str(params.get("request", {}).get("url", ""))
        if request_url.startswith(("data:", "about:", "blob:")):
            await cdp.call("Fetch.continueRequest", {"requestId": params["requestId"]}, session=sid)
            return 0
        with contextlib.suppress(BrowserError):
            await cdp.call("Fetch.failRequest", {"requestId": params["requestId"], "errorReason": "BlockedByClient"}, session=sid)
        problems.append(f"Nachgeladen wurde nicht (kein Netzwerk): {request_url[:120]}")
        return 1
    if method == "Runtime.exceptionThrown":
        detail = params.get("exceptionDetails", {})
        text = detail.get("exception", {}).get("description") or detail.get("text") or "Skriptfehler"
        problems.append("Skriptfehler: " + str(text).splitlines()[0][:200])
    elif method == "Runtime.consoleAPICalled" and params.get("type") == "error":
        parts = [str(a.get("value", a.get("description", ""))) for a in params.get("args", [])]
        problems.append("console.error: " + " ".join(parts)[:200])
    elif method == "Log.entryAdded" and params.get("entry", {}).get("level") == "error":
        entry = params["entry"]
        if "BLOCKED_BY_CLIENT" not in str(entry.get("text", "")):
            problems.append("Fehler: " + str(entry.get("text", ""))[:200])
    return 0
