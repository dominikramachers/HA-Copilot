"""Live-Gespräch: durchgehend sprechen und zuhören über GPT-Live von OpenAI (nur mit ``voice.live``).

GPT-Live ist hier nur Ohr und Mund: Es hört zu, plaudert kurz und spricht die Antworten. Alles, was das Zuhause betrifft,
gibt es als Auftrag weiter (``delegation.type = client``). Den Auftrag holt die Oberfläche ab und schickt ihn denselben Weg
wie jede gesprochene Nachricht (Schnellpfad, sonst Claude). Rechte und Sperren gelten damit unverändert, und der Schlüssel
bleibt im Add-on: Der Browser bekommt nur die Antwort auf sein Verbindungsangebot (WebRTC) und darf über den Datenkanal
ausschließlich die unten genannten Ereignisse senden. Der Ton läuft direkt zwischen Browser und OpenAI.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from .i18n import tr
from .voice import DEFAULT_GENDER, VoiceError, _openai_failure

log = logging.getLogger("copilot.live")

LIVE_URL = "https://api.openai.com/v1/live/sessions"
MODEL = "gpt-live-1.2"
VOICES = {"de": {"female": "nuri", "male": "flitz"}, "en": {"female": "marin", "male": "meridian"}}
STANDBY_SECONDS = 10      # nach so viel Stille rechnet OpenAI den günstigeren Bereitschaftstarif
CLOSE_SECONDS = 45        # so lange nichts gesagt: die Oberfläche beendet das Gespräch
MAX_SECONDS = 15 * 60     # längstes Gespräch am Stück
ALIVE_SECONDS = 10        # so oft meldet sich die offene Oberfläche
SILENT_SECONDS = 35       # so lange keine Meldung: das Add-on legt bei OpenAI auf
ACK_DELAY_MS = 800        # Zeit für die Oberfläche, die automatische Zwischenansage von OpenAI abzubestellen
MAX_SDP = 100_000
# Was der Browser über den Datenkanal senden darf: Ergebnisse melden, stumm schalten, beenden. Keine neuen Anweisungen.
CLIENT_EVENTS = (
    "session.commentary.append", "session.thinking.append", "session.input_audio.mute",
    "session.input_audio.unmute", "session.close",
)
SERVER_EVENTS = (
    "session.started", "session.closed", "session.delegation.created", "session.input_transcript.delta",
    "session.output_transcript.delta", "session.paused", "session.resumed", "session.usage.updated", "error",
)


def voice_name(language: str, gender: str) -> str:
    table = VOICES.get(language) or VOICES["en"]
    return table.get(gender) or table[DEFAULT_GENDER]


def instructions(app_name: str, person: str, language: str, gender: str, extra: str = "") -> str:
    speak = "Deutsch" if language == "de" else "Englisch"
    role = "der Sprachassistent" if gender == "male" else "die Sprachassistentin"
    text = (
        f"Du bist {app_name or 'HA Copilot'}, {role} im Zuhause von {person or 'deiner Person'}. Sprich {speak}, "
        "natürlich, freundlich und kurz, höchstens zwei bis drei Sätze.\n"
        "Du selbst kannst keine Geräte bedienen und weißt nichts über ihren Zustand. Gib deshalb alles weiter "
        "(delegieren), was das Zuhause, Geräte, Werte, Räume, Termine, Erinnerungen, Gemerktes, Aktuelles, Rechnen mit "
        "Werten oder Nachschlagen betrifft, und warte auf das Ergebnis. Behaupte nie, etwas sei erledigt, und nenne nie "
        "einen Wert, bevor das Ergebnis da ist.\n"
        "Gibst du etwas weiter, sag dazu nichts: keine Bestätigung und keine Ankündigung wie „Alles klar“, „Moment“ oder "
        "„Ich schaue nach“. Bleib still und sprich erst, wenn das Ergebnis da ist. Nur Begrüßungen und reine Plauderei "
        "beantwortest du selbst.\n"
        "Das Ergebnis gibst du sinngemäß und knapp wieder, ohne etwas hinzuzuerfinden und ohne Gerätekennungen.\n"
        "Schlösser, Türen, Tore und Alarmanlagen gehen nicht per Sprache, nur getippt im Chat.\n"
        "Gespräche, die offensichtlich nicht dir gelten, und Ton aus Fernseher oder Radio beantwortest du nicht und "
        "gibst sie nicht weiter."
    )
    if extra.strip():
        text += "\nZusätzliche Wünsche der Person, die das Add-on eingerichtet hat: " + extra.strip()
    return text


def session_config(app_name: str, person: str, language: str, gender: str, extra: str = "") -> dict:
    return {
        "model": MODEL,
        "instructions": instructions(app_name, person, language, gender, extra),
        "audio": {"output": {"voice": voice_name(language, gender)}},
        "delegation": {"type": "client", "acknowledgement_delay_ms": ACK_DELAY_MS},
        "wake_policy": {"type": "speech"},
        "idle_timeout_s": STANDBY_SECONDS,
        "store": False,
        "client": {"data_channel": {
            "allowed_client_events": list(CLIENT_EVENTS),
            "allowed_server_events": [{"type": event} for event in SERVER_EVENTS],
        }},
    }


async def create_session(key: str, config: dict, sdp: str, transport: httpx.AsyncBaseTransport | None = None) -> tuple[str, str]:
    """Sitzung bei OpenAI anlegen: ``(Sitzungs-ID, SDP-Antwort für den Browser)``."""
    try:
        async with httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(20, connect=10)) as client:
            response = await client.post(
                LIVE_URL, headers={"Authorization": f"Bearer {key}"},
                json={"session": config, "transport": {"type": "webrtc", "sdp": sdp}},
            )
    except (httpx.HTTPError, TimeoutError) as exc:
        log.warning("OpenAI (Live-Gespräch) nicht erreichbar: %s", type(exc).__name__)
        raise VoiceError(tr("Das Live-Gespräch ist gerade nicht erreichbar.")) from None
    if response.status_code not in (200, 201):
        raise _openai_failure(response)  # schreibt Status und Grund ins Protokoll
    try:
        data = response.json()
        return str(data["session"]["id"]), str(data["transport"]["sdp"])
    except (ValueError, KeyError, TypeError):
        raise VoiceError(tr("Das Live-Gespräch hat eine unlesbare Antwort geliefert.")) from None


@dataclass
class OpenSession:
    profile_id: str
    started: float
    seen: float


class LiveSessions:
    """Offene Live-Gespräche. OpenAI rechnet nach Dauer, deshalb verlässt sich das Add-on nicht allein auf den Browser.

    Die Oberfläche meldet sich regelmäßig und sagt Bescheid, wenn sie beendet. Bleibt die Meldung aus, ist das Gespräch zu
    lang oder fährt das Add-on herunter, legt das Add-on selbst bei OpenAI auf. Jedes Ende steht im Protokoll.
    """

    def __init__(self, key: str, transport: httpx.AsyncBaseTransport | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.key = key
        self.transport = transport
        self.clock = clock
        self.open: dict[str, OpenSession] = {}

    def add(self, session_id: str, profile_id: str) -> None:
        now = self.clock()
        self.open[session_id] = OpenSession(profile_id, now, now)

    def alive(self, session_id: str, profile_id: str) -> bool:
        """Meldung der Oberfläche. ``False`` = dieses Gespräch gibt es nicht (mehr)."""
        entry = self.open.get(session_id)
        if entry is None or entry.profile_id != profile_id:
            return False
        entry.seen = self.clock()
        return True

    async def end(self, session_id: str, profile_id: str, reason: str, confirmed: bool, seconds: float | None = None) -> None:
        """Die Oberfläche hat beendet. Hat OpenAI das Ende nicht bestätigt, legt das Add-on selbst auf."""
        entry = self.open.get(session_id)
        if entry is None or entry.profile_id != profile_id:
            return
        del self.open[session_id]
        result = "von OpenAI bestätigt" if confirmed else await self._hangup(session_id)
        if confirmed and seconds is not None:
            result += f", laut OpenAI {seconds:.0f} s Sprachzeit"
        self._log(session_id, entry, reason, result)

    async def sweep(self) -> None:
        """Wächter: verwaiste und zu lange Gespräche auflegen."""
        now = self.clock()
        expired = []
        for session_id, entry in list(self.open.items()):
            if now - entry.seen > SILENT_SECONDS:
                expired.append((session_id, "keine Meldung mehr von der Oberfläche"))
            elif now - entry.started > MAX_SECONDS + SILENT_SECONDS:
                expired.append((session_id, "längste Dauer überschritten"))
        await self._drop(expired)

    async def close_all(self) -> None:
        await self._drop([(session_id, "Add-on wird beendet") for session_id in list(self.open)])

    async def _drop(self, expired: list[tuple[str, str]]) -> None:
        async def drop(session_id: str, reason: str) -> None:
            entry = self.open.pop(session_id, None)
            if entry is not None:
                self._log(session_id, entry, reason, await self._hangup(session_id))

        await asyncio.gather(*(drop(*item) for item in expired))

    def _log(self, session_id: str, entry: OpenSession, reason: str, result: str) -> None:
        log.info("Sprache: Live-Gespräch beendet (%s) nach %.0f s, Grund: %s; %s", session_id, self.clock() - entry.started, reason, result)

    async def _hangup(self, session_id: str) -> str:
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=httpx.Timeout(5)) as client:
                response = await client.post(f"{LIVE_URL}/{quote(session_id, safe='')}/hangup",
                                             headers={"Authorization": f"Bearer {self.key}"})
        except (httpx.HTTPError, TimeoutError) as exc:
            log.warning("Live-Gespräch: Auflegen bei OpenAI nicht möglich: %s", type(exc).__name__)
            return "Auflegen bei OpenAI nicht möglich"
        if response.status_code < 300:
            return "bei OpenAI aufgelegt"
        if response.status_code == 404:
            return "bei OpenAI schon beendet"
        log.warning("Live-Gespräch: Auflegen bei OpenAI fehlgeschlagen (Status %d)", response.status_code)
        return f"Auflegen bei OpenAI fehlgeschlagen (Status {response.status_code})"
