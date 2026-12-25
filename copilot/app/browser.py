"""Eigener Browser im Add-on: eine Seite rendern und als Bild festhalten, damit die KI ihr Ergebnis ansehen kann.

Chromium läuft headless und wird nur für die Dauer einer Aufnahme gestartet (kein Dauerprozess, kein Speicher im Leerlauf).
Gesteuert wird er über das DevTools-Protokoll auf einer lokalen WebSocket-Verbindung; dafür braucht es keine weitere Bibliothek
als ``websockets``, die das Add-on ohnehin hat.

Derselbe Browser ist die Sandbox, in der die KI kurze JavaScript-Programme ausführt (``run_script``, Werkzeug ``code_run``):
ohne Netzwerk, ohne Dateisystem, ohne Zugangsdaten.

Sicherheit (Seiten und Programme stammen von der KI):

* Das Netzwerk ist gesperrt: DNS-Auflösung ist abgeschaltet, jede Anfrage läuft in einen toten Proxy bzw. wird abgelehnt, und
  WebRTC darf nur über diesen Proxy (sonst gingen dessen UDP-Pakete am Proxy vorbei nach außen).
  Es gibt also weder Abfragen an Home Assistant noch ins Internet.
* Der Prozess bekommt keine Umgebungsvariablen des Add-ons (keine Tokens) und läuft, wenn möglich, als eigener Benutzer ohne Rechte.
* Eigenes, leeres Profilverzeichnis je Lauf, das danach gelöscht wird.
* Zeitlimit für den ganzen Vorgang, Größenlimit für Eingaben und Ausgaben; der Prozess wird in jedem Fall beendet.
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
SANDBOX_USER = "copilot-browser"  # im Dockerfile angelegt; fehlt er (Entwicklung, Tests), läuft der Browser als aktueller Benutzer
MAX_ACTIONS = 30
ACTIONS = ("click", "type", "select", "press", "wait", "scroll", "read")
SCRIPT_TIMEOUT, SCRIPT_TIMEOUT_MAX = 15, 60  # Sekunden Rechenzeit je Programm
MAX_OUTPUT_CHARS = 20_000
MAX_SAVED_FILES = 5
MAX_SAVED_CHARS = 2_000_000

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


def _sandbox_account() -> tuple[int, int] | None:
    """Benutzer und Gruppe für den Browser, wenn das Add-on als root läuft und der Benutzer angelegt ist."""
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        return None
    try:
        import pwd
        entry = pwd.getpwnam(SANDBOX_USER)
    except (ImportError, KeyError):
        return None
    return entry.pw_uid, entry.pw_gid


def _spawn_options(home: Path, account: tuple[int, int] | None) -> dict[str, Any]:
    """Umgebung des Browsers: nichts vom Add-on (dort stehen Tokens), nur was er zum Laufen braucht."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "TMPDIR": str(home), "LANG": os.environ.get("LANG", "C.UTF-8")}
    env.update({k: os.environ[k] for k in ("TZ", "FONTCONFIG_PATH", "SystemRoot", "XDG_RUNTIME_DIR") if k in os.environ})
    options: dict[str, Any] = {"env": env}
    if account:
        options.update(user=account[0], group=account[1], extra_groups=[])
    return options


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


def _check_args(html: str, device: str, width: int | None, height: int | None, full_page: bool, max_bytes: int | None = None) -> tuple[int, int, bool]:
    if not html.strip():
        raise BrowserError("Die Seite ist leer.")
    if len(html.encode("utf-8")) > (max_bytes or MAX_HTML_BYTES):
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
                     dark: bool = False, wait_ms: int = 0, actions: list[dict] | None = None, max_bytes: int | None = None) -> tuple[bytes, dict]:
    """Seite (vollständiges HTML) rendern: ``(PNG-Bytes, Infos)``. Wirft ``BrowserError`` mit einer Meldung für die KI.

    ``actions``: Bedienschritte nach dem Laden (klicken, tippen, lesen …), danach entsteht das Bild.
    ``max_bytes``: nur für Seiten, die das Add-on selbst zusammensetzt (mit mitgelieferter Bibliothek).
    """
    w, h, mobile = _check_args(html, device, width, height, full_page, max_bytes)
    steps = _check_actions(actions)
    exe = chrome_path()
    if not exe:
        raise BrowserError(
            "In diesem Add-on ist kein Browser installiert, deshalb kann ich die Seite nicht ansehen. "
            "Prüfe den Quelltext sorgfältig und sage der Person ehrlich, dass du das Ergebnis nicht gesehen hast."
        )
    try:
        return await asyncio.wait_for(_run(exe, html, w, h, mobile, full_page, dark, max(0, min(int(wait_ms or 0), 5000)), steps), TOTAL_TIMEOUT)
    except asyncio.TimeoutError:
        raise BrowserError("Die Aufnahme hat zu lange gedauert (Endlosschleife im Skript?). Vereinfache die Seite.") from None


def _check_actions(actions: list[dict] | None) -> list[dict]:
    if not actions:
        return []
    if not isinstance(actions, list) or len(actions) > MAX_ACTIONS:
        raise BrowserError(f"actions muss eine Liste mit höchstens {MAX_ACTIONS} Schritten sein.")
    out = []
    for number, step in enumerate(actions, 1):
        do = str(step.get("do") or "") if isinstance(step, dict) else ""
        if do not in ACTIONS:
            raise BrowserError(f"Schritt {number}: do muss eines von {', '.join(ACTIONS)} sein.")
        target = str(step.get("target") or "")[:300]
        if do in ("click", "type", "select", "read") and not target:
            raise BrowserError(f"Schritt {number}: target (CSS-Selektor) fehlt.")
        out.append({"do": do, "target": target, "text": str(step.get("text") or "")[:2000]})
    return out


@contextlib.asynccontextmanager
async def _session(exe: str, extra_args: tuple[str, ...] = ()):
    """Ein frischer Browser mit leerer Seite ohne Netzwerk: ``(cdp, Sitzung, Frame-Kennung)``; danach ist alles wieder weg."""
    profile = Path(tempfile.mkdtemp(prefix="copilot-browser-"))
    proc: asyncio.subprocess.Process | None = None
    cdp: _Cdp | None = None
    try:
        account = _sandbox_account()
        if account:
            os.chown(profile, *account)
        args = [
            exe, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--hide-scrollbars", "--mute-audio",
            "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
            "--disable-sync", "--disable-component-update", "--disable-default-apps", "--disable-features=Translate,MediaRouter",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",  # kein DNS: nichts erreicht das Netz
            "--proxy-server=127.0.0.1:9", "--proxy-bypass-list=<-loopback>",
            # WebRTC verschickt sonst UDP an jede IP-Adresse, am Proxy vorbei
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--webrtc-ip-handling-policy=disable_non_proxied_udp",
            "--remote-debugging-port=0", "--force-color-profile=srgb", *extra_args,
        ]
        for attempt in range(1, START_ATTEMPTS + 1):
            data_dir = profile / str(attempt)  # je Versuch ein frisches Profil
            data_dir.mkdir()
            if account:
                os.chown(data_dir, *account)
            proc = await asyncio.create_subprocess_exec(
                *args, f"--user-data-dir={data_dir}", "about:blank",
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, **_spawn_options(data_dir, account),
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
        frame = (await cdp.call("Page.getFrameTree", session=sid))["frameTree"]["frame"]["id"]
        yield cdp, sid, frame
    finally:
        if cdp is not None:
            await cdp.close()
        if proc is not None:
            await _kill(proc)
        shutil.rmtree(profile, ignore_errors=True)


async def _evaluate(cdp: _Cdp, sid: str, expression: str, problems: list[str], *, timeout_ms: int = 10_000) -> tuple[Any, str]:
    """Ausdruck in der Seite ausführen (Netzwerk bleibt gesperrt, während er läuft): ``(Wert, Fehlertext)``."""
    task = asyncio.ensure_future(cdp.call(
        "Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True, "timeout": timeout_ms}, session=sid))
    try:
        while not task.done():
            getter = asyncio.ensure_future(cdp.events.get())
            done, _ = await asyncio.wait({task, getter}, return_when=asyncio.FIRST_COMPLETED)
            if getter in done:
                await _handle(cdp, sid, getter.result(), problems)
            else:
                getter.cancel()
        result = task.result()
    finally:
        task.cancel()
    detail = result.get("exceptionDetails")
    if detail:
        text = detail.get("exception", {}).get("description") or detail.get("text") or "Skriptfehler"
        return None, str(text)[:1000]
    return result.get("result", {}).get("value"), ""


_ACT_JS = """(async (s) => {
  const el = s.target ? document.querySelector(s.target) : null;
  if (s.target && !el) return {error: "kein Element zu " + s.target};
  const fire = (node, type) => node.dispatchEvent(new Event(type, {bubbles: true}));
  if (s.do === "click") { el.scrollIntoView({block: "center"}); el.click(); }
  else if (s.do === "type") { el.focus(); if ("value" in el) el.value = s.text; else el.textContent = s.text; fire(el, "input"); fire(el, "change"); }
  else if (s.do === "select") { el.value = s.text; fire(el, "input"); fire(el, "change"); }
  else if (s.do === "press") {
    const node = el || document.activeElement || document.body, key = s.text || "Enter";
    for (const type of ["keydown", "keypress", "keyup"]) node.dispatchEvent(new KeyboardEvent(type, {key, bubbles: true}));
    if (key === "Enter" && node.form) node.form.requestSubmit();
  }
  else if (s.do === "wait") await new Promise((r) => setTimeout(r, Math.min(Number(s.text) || 500, 3000)));
  else if (s.do === "scroll") { if (el) el.scrollIntoView(); else window.scrollBy(0, Number(s.text) || window.innerHeight); }
  else if (s.do === "read") return {value: String("value" in el && el.tagName !== "BUTTON" && el.tagName !== "LI" ? el.value : el.innerText).slice(0, 500)};
  await new Promise((r) => setTimeout(r, 80));
  return {};
})"""


async def _run(exe: str, html: str, w: int, h: int, mobile: bool, full_page: bool, dark: bool, wait_ms: int, actions: list[dict]) -> tuple[bytes, dict]:
    async with _session(exe) as (cdp, sid, frame):
        await cdp.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": mobile}, session=sid)
        if dark:
            await cdp.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "dark"}]}, session=sid)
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
        steps: list[str] = []
        for number, step in enumerate(actions, 1):
            value, error = await _evaluate(cdp, sid, f"{_ACT_JS}({json.dumps(step)})", problems)
            error = error or (value or {}).get("error", "")
            label = f"{number}. {step['do']} {step['target']}".rstrip()
            if error:
                steps.append(f"{label}: Fehler: {error.splitlines()[0][:200]}")
            elif step["do"] == "read":
                steps.append(f"{label} = {(value or {}).get('value', '')!r}")
            else:
                steps.append(f"{label}: ok")
        if actions:
            await asyncio.sleep(0.3)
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
        info["steps"] = steps
        return data, info


# Umgebung eines Programms: Ausgaben sammeln, Dateien zum Herunterladen merken, CSV lesen. Der Code selbst steht in einer
# asynchronen Funktion, damit ``await`` und ``return`` funktionieren.
_SCRIPT_PRELUDE = r"""
globalThis.__out = []; globalThis.__saved = {};
(() => {
  let size = 0;
  const show = (v) => { if (typeof v === "string") return v; if (v instanceof Error) return String(v.stack || v);
    try { const t = JSON.stringify(v, (k, x) => x instanceof Map ? Object.fromEntries(x) : x instanceof Set ? [...x] : typeof x === "bigint" ? String(x) : x); return t === undefined ? String(v) : t; }
    catch (e) { return String(v); } };
  globalThis.__show = show;
  const log = (...a) => { if (size > %(output)d) return; const line = a.map(show).join(" "); size += line.length; globalThis.__out.push(line); };
  for (const k of ["log", "info", "warn", "error", "debug", "table"]) console[k] = log;
  globalThis.save = (name, content) => { globalThis.__saved[String(name)] = typeof content === "string" ? content : JSON.stringify(content, null, 2); };
  globalThis.csv = (text, sep) => {
    text = String(text).replace(/^\uFEFF/, "");
    if (!sep) { const head = text.split("\n", 1)[0]; sep = [";", "\t", ","].sort((a, b) => head.split(b).length - head.split(a).length)[0]; }
    const rows = []; let row = [], cell = "", quoted = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (quoted) { if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else quoted = false; } else cell += c; }
      else if (c === '"') quoted = true;
      else if (c === sep) { row.push(cell); cell = ""; }
      else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cell); rows.push(row); row = []; cell = ""; }
      else cell += c;
    }
    if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
    return rows;
  };
})();
"""


async def run_script(code: str, *, files: dict[str, str] | None = None, sheets: dict[str, Any] | None = None, timeout: int = SCRIPT_TIMEOUT) -> dict:
    """JavaScript in der Sandbox ausführen: ``{"output": [...], "result": str | None, "error": str, "saved": {name: text}}``."""
    if not code or not code.strip():
        raise BrowserError("code fehlt.")
    if len(code) > 100_000:
        raise BrowserError("Das Programm ist zu lang (höchstens 100 000 Zeichen).")
    exe = chrome_path()
    if not exe:
        raise BrowserError("In diesem Add-on ist kein Browser installiert, deshalb kann ich keinen Code ausführen.")
    seconds = max(1, min(int(timeout or SCRIPT_TIMEOUT), SCRIPT_TIMEOUT_MAX))
    try:
        return await asyncio.wait_for(_script(exe, code, files or {}, sheets or {}, seconds), seconds + START_TIMEOUT * START_ATTEMPTS + 5)
    except asyncio.TimeoutError:
        raise BrowserError(f"Das Programm lief länger als {seconds} Sekunden oder brauchte zu viel Speicher und wurde abgebrochen.") from None


async def _script(exe: str, code: str, files: dict[str, str], sheets: dict[str, Any], seconds: int) -> dict:
    async with _session(exe, ("--js-flags=--max-old-space-size=512",)) as (cdp, sid, _frame):
        problems: list[str] = []
        data = f"globalThis.files = {json.dumps(files)}; globalThis.sheets = {json.dumps(sheets)};"
        _, error = await _evaluate(cdp, sid, _SCRIPT_PRELUDE % {"output": MAX_OUTPUT_CHARS} + data, problems, timeout_ms=30_000)
        if error:
            raise BrowserError("Die Sandbox ließ sich nicht vorbereiten: " + error.splitlines()[0][:200])
        wrapped = (
            "(async () => { let __r, __e = ''; try { __r = await (async () => {\n" + code + "\n})(); } catch (x) { __e = String(x && x.stack || x); }\n"
            f"return {{output: __out, result: __r === undefined ? null : __show(__r).slice(0, {MAX_OUTPUT_CHARS}), error: __e.slice(0, 2000), saved: __saved}}; }})()"
        )
        try:
            value, error = await _evaluate(cdp, sid, wrapped, problems, timeout_ms=seconds * 1000)
        except BrowserError:  # z. B. ein Versprechen, das nie eingelöst wird
            raise BrowserError("Das Programm hat kein Ergebnis geliefert (wartet es auf etwas, das nie passiert, z. B. auf das Netzwerk?).") from None
        if error or not isinstance(value, dict):
            if "Execution was terminated" in error:
                raise asyncio.TimeoutError
            return {"output": [], "result": None, "error": error or "Das Programm lieferte nichts zurück.", "saved": {}}
        return value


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
