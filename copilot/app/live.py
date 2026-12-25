"""Live-Gespräch: durchgehend sprechen und zuhören über GPT-Live von OpenAI (nur mit ``voice.live``).

GPT-Live ist hier nur Ohr und Mund: Es hört zu, plaudert kurz und spricht die Antworten. Alles, was das Zuhause betrifft,
gibt es als Auftrag weiter (``delegation.type = client``). Den Auftrag holt die Oberfläche ab und schickt ihn denselben Weg
wie jede gesprochene Nachricht (Schnellpfad, sonst Claude). Rechte und Sperren gelten damit unverändert, und der Schlüssel
bleibt im Add-on: Der Browser bekommt nur die Antwort auf sein Verbindungsangebot (WebRTC) und darf über den Datenkanal
ausschließlich die unten genannten Ereignisse senden. Der Ton läuft direkt zwischen Browser und OpenAI.
"""
from __future__ import annotations

import logging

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
        "einen Wert, bevor das Ergebnis da ist. Während du wartest, sag höchstens ein kurzes „Moment“. Nur Begrüßungen "
        "und reine Plauderei beantwortest du selbst.\n"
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
        "delegation": {"type": "client", "acknowledgement_delay_ms": 600},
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
