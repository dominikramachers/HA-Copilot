"""Sprache: Spracherkennung, Sprachausgabe und der schnelle Pfad für Gerätebefehle.

Die Oberfläche nimmt einen Satz auf und schickt ihn als WAV (16 Bit, mono). Daraus wird hier Text: über OpenAI, wenn ein
Schlüssel eingetragen ist, sonst (oder wenn OpenAI scheitert) über die Spracherkennung der bevorzugten Assist-Pipeline von
Home Assistant. Ton wird nie gespeichert und nicht protokolliert. Vorgelesen wird von der Stimme des Geräts oder von der
Sprachausgabe der Assist-Pipeline (z. B. Piper), wahlweise weiblich (Standard) oder männlich.

Der schnelle Pfad (``quick_command``) gibt einen Satz zuerst an die eingebaute Satzerkennung von Home Assistant. Versteht
sie ihn, wird sofort geschaltet, ohne KI. Ein Probelauf nennt vorher die Zielgeräte: heikle Geräte (Schlösser, Alarm,
Türen und Tore) werden per Sprache nie bedient.
"""
from __future__ import annotations

import io
import logging
import re
import wave
from dataclasses import dataclass, field
from typing import Any

import httpx

from .ha_client import HaApi, HaApiError
from .ha_tools import DOOR_CLASSES, RANK, SENSITIVE_DOMAINS_ALWAYS
from .i18n import tr

log = logging.getLogger("copilot.voice")

OPENAI_URL = "https://api.openai.com/v1/audio"
STT_MODEL = "gpt-transcribe"
GENDERS = ("female", "male")
DEFAULT_GENDER = "female"
# Namen der Stimmen von Piper und Home Assistant Cloud nach Klang; die Reihenfolge ist die Vorliebe bei der Auswahl
FEMALE_VOICES = (
    "ramona", "kerstin", "eva_k", "katja", "amala", "seraphina", "louisa", "maja", "tanja", "gisela", "klarissa", "elke",
    "leni", "ingrid", "vreni", "amy", "lessac", "kathleen", "kristin", "cori", "alba", "jenny_dioco", "jenny", "ljspeech",
    "aria", "ava", "emma", "michelle", "ana", "sonia", "libby",
)
MALE_VOICES = (
    "thorsten", "karlsson", "pavoque", "conrad", "killian", "florian", "bernd", "christoph", "kasper", "klaus", "ralf",
    "jonas", "jan", "thorsten_emotional", "ryan", "joe", "john", "bryce", "alan", "norman", "kusal", "danny", "guy",
    "davis", "andrew", "brian", "christopher", "eric",
)
VOICE_QUALITY = ("medium", "low", "x_low", "high")  # „high“ zuletzt: auf kleinen Rechnern zu langsam
REQUEST_TIMEOUT = 40
MAX_SECONDS = 45  # längste Aufnahme je Satz
MIN_SECONDS = 0.25
MAX_AUDIO_BYTES = 48000 * 2 * MAX_SECONDS + 4096  # WAV, 16 Bit, mono, bis 48 kHz
MAX_SPEAK_CHARS = 700  # ein Stück Antwort je Aufruf der Sprachausgabe (die Oberfläche schickt Satz für Satz)
MAX_TEXT_CHARS = 600  # ein gesprochener Satz für den schnellen Pfad
HA_AGENT = "conversation.home_assistant"

# Hinweis an die KI für gesprochene Antworten (wird an die Sitzungshinweise angehängt)
VOICE_NOTE = (
    "Diese Nachricht wurde gesprochen (Spracherkennung, Hörfehler sind möglich) und deine Antwort wird vorgelesen. "
    "Antworte deshalb kurz und so, wie man spricht: höchstens zwei bis drei Sätze, kein Markdown, keine Listen, keine "
    "Tabellen, keine Codeblöcke, keine Emojis, keine Entitäts-IDs, keine Anführungszeichen um Namen. Kurze Sätze, keine "
    "Abkürzungen und keine englischen Fachwörter, wo es ein deutsches Wort gibt. "
    "Wenn du etwas geschaltet hast, bestätige es nur kurz und natürlich, mit den Worten der Person und ohne Technik, "
    "zum Beispiel „Das Licht im Bad ist an.“ oder „Erledigt.“. Nenne dabei nie Namen oder Kennungen von Geräten, "
    "Schaltern oder Bereichen aus Home Assistant (zum Beispiel „Lichtschalter“ oder „Bereich bad“) und beginne nicht mit "
    "„Ich habe …“. Fragt die Person nach einem Wert, nenne nur den Wert in einem Satz. "
    "Schreibe Zahlen und Einheiten so, wie man sie spricht: „21 Grad“, „40 Prozent“, „zwei Kilowattstunden“. "
    "Ist etwas zu lang zum Vorlesen, nenne das Wichtigste und biete an, den Rest hier im Chat aufzuschreiben. "
    "Ist der Satz unverständlich, frage kurz nach. "
    "Per Sprache sind Schlösser, Alarmanlagen, Türen und Tore gesperrt und Rückfragen werden automatisch abgelehnt: "
    "sag dann, dass das nur getippt im Chat geht."
)


def voice_note(instructions: str = "") -> str:
    """Der Hinweis für gesprochene Antworten, auf Wunsch mit eigenen Wünschen aus ``voice.instructions``."""
    note = VOICE_NOTE
    if instructions.strip():
        note += " Zusätzliche Wünsche der Person, die das Add-on eingerichtet hat: " + instructions.strip()
    return note


def _voice_parts(voice_id: str) -> tuple[str, str]:
    """``(Name, Qualität)`` einer Stimmen-Kennung: Piper „de_DE-thorsten-medium“, Cloud „KatjaNeural“."""
    parts = str(voice_id or "").lower().split("-")
    if len(parts) == 3 and parts[2] in VOICE_QUALITY:
        return parts[1], parts[2]
    return re.sub(r"(multilingual)?neural$", "", parts[-1]), ""


def voice_gender(voice_id: str) -> str:
    """``female``, ``male`` oder leer (unbekannt)."""
    name = _voice_parts(voice_id)[0]
    if "female" in name:
        return "female"
    if "male" in name:
        return "male"
    return "female" if name in FEMALE_VOICES else "male" if name in MALE_VOICES else ""


def pick_voice(voices: list[str], current: str, gender: str) -> str | None:
    """Stimme für die gewählte Art: ``""`` = die in Home Assistant eingestellte nehmen, ``None`` = keine passende da.

    Weiblich ist der Standard: die eingestellte Stimme bleibt, solange sie nicht erkennbar männlich ist.
    """
    now = voice_gender(current)
    if now == gender or (gender == DEFAULT_GENDER and not now):
        return ""
    order = FEMALE_VOICES if gender == "female" else MALE_VOICES

    def rank(voice_id: str) -> tuple[int, int, str]:
        name, quality = _voice_parts(voice_id)
        return (order.index(name) if name in order else len(order),
                VOICE_QUALITY.index(quality) if quality in VOICE_QUALITY else 0, voice_id)

    fitting = sorted((v for v in voices if voice_gender(v) == gender), key=rank)
    return fitting[0] if fitting else None


class VoiceError(Exception):
    """Sprache nicht möglich; ``str()`` ist die Meldung für die Person."""


def read_wav(data: bytes) -> tuple[bytes, int]:
    """WAV prüfen und ``(PCM, Abtastrate)`` liefern: 16 Bit, mono, 8 bis 48 kHz, nicht zu kurz und nicht zu lang."""
    try:
        with wave.open(io.BytesIO(data), "rb") as source:
            channels, width, rate, frames = source.getnchannels(), source.getsampwidth(), source.getframerate(), source.getnframes()
            pcm = source.readframes(frames)
    except (wave.Error, EOFError, ValueError, OSError):
        raise VoiceError(tr("Die Aufnahme konnte nicht gelesen werden.")) from None
    if channels != 1 or width != 2 or not 8000 <= rate <= 48000:
        raise VoiceError(tr("Die Aufnahme hat ein unerwartetes Format."))
    seconds = len(pcm) / (2 * rate)
    if seconds < MIN_SECONDS:
        raise VoiceError(tr("Die Aufnahme war zu kurz."))
    if seconds > MAX_SECONDS + 1:
        raise VoiceError(tr("Die Aufnahme ist zu lang."))
    return pcm, rate


def strip_wake(text: str, name: str) -> str:
    """Den Namen der KI am Satzanfang entfernen: „Aria, mach das Licht aus“ → „mach das Licht aus“."""
    text = " ".join(text.split())
    name = name.strip()
    if not name:
        return text
    pattern = r"^(?:(?:hey|hallo|hi|ok|okay)[\s,]+)?" + re.escape(name) + r"(?![\w-])[\s,.:;!?-]*"
    rest = re.sub(pattern, "", text, count=1, flags=re.IGNORECASE)
    return rest.strip() if rest != text else text


def _api_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
        err = payload.get("error", payload) if isinstance(payload, dict) else {}
        text = err.get("message") if isinstance(err, dict) else str(err)
    except ValueError:
        text = response.text
    return re.sub(r"\s+", " ", str(text or "")).strip()[:200]


def _openai_failure(response: httpx.Response) -> VoiceError:
    status, message = response.status_code, _api_message(response)
    log.warning("OpenAI (Sprache) meldet HTTP %s: %s", status, message)
    if status in (401, 403):
        return VoiceError(tr("OpenAI hat den Schlüssel abgelehnt. Bitte den OpenAI-Schlüssel in der Konfiguration (Gruppe „Sprechen mit der KI“) prüfen."))
    if status == 402 or (status == 429 and re.search(r"quota|billing|credit|insufficient|exhaust", message, re.I)):
        return VoiceError(tr("Das Guthaben bei OpenAI ist aufgebraucht."))
    if status == 429:
        return VoiceError(tr("OpenAI bremst gerade. Bitte gleich noch einmal versuchen."))
    return VoiceError(tr("OpenAI meldet einen Fehler (HTTP {status}).", status=status))


@dataclass
class QuickResult:
    """Ergebnis des schnellen Pfads: ``speech`` ist der Satz von Home Assistant, ``blocked`` = heikles Gerät, nichts ausgeführt."""

    speech: str
    blocked: bool = False
    targets: list[str] = field(default_factory=list)


class VoiceService:
    """Spracherkennung und Sprachausgabe für alle Personen (Schlüssel und Verbindung aus der Konfiguration)."""

    def __init__(self, settings: Any, ha: HaApi | None = None, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.openai_key = getattr(settings, "voice_openai_key", "")
        self.output = getattr(settings, "voice_output", "device")
        self.name = getattr(settings, "app_name", "")
        self.language = getattr(settings, "language", "de")
        self.ha = ha if ha is not None and ha.enabled else None
        self.transport = transport

    # ------------------------------------------------------------------ Stand

    async def provider(self) -> str:
        """Dienst für die Spracherkennung: ``openai``, ``ha`` (Assist-Pipeline) oder leer (nichts eingerichtet)."""
        if self.openai_key:
            return "openai"
        if self.ha is not None and (await self.ha.pipeline_engines())["stt"]:
            return "ha"
        return ""

    async def speech(self) -> str:
        """Woher die Stimme kommt: ``device`` (Stimme des Geräts) oder ``ha`` (Sprachausgabe von Home Assistant)."""
        if self.output == "service" and await self._has_tts():
            return "ha"
        return "device"

    async def genders(self) -> list[str]:
        """Welche Stimmen die Sprachausgabe von Home Assistant liefern kann (leer: keine Sprachausgabe)."""
        if not await self._has_tts():
            return []
        profile = await self._tts_profile()
        return [g for g in GENDERS if pick_voice(profile["voices"], profile["voice"], g) is not None]

    async def _has_tts(self) -> bool:
        return self.ha is not None and bool((await self.ha.pipeline_engines())["tts"])

    async def _tts_profile(self) -> dict:
        try:
            return await self.ha.tts_profile()  # type: ignore[union-attr]
        except HaApiError as exc:
            log.info("Stimmen von Home Assistant nicht abrufbar: %s", exc)
            return {"engine": "", "language": "", "voice": "", "voices": []}

    # ---------------------------------------------------------- Spracherkennung

    async def transcribe(self, wav: bytes) -> str:
        pcm, rate = read_wav(wav)
        provider = await self.provider()
        if provider == "openai":
            try:
                return await self._openai_stt(wav)
            except VoiceError:
                if self.ha is None or not (await self.ha.pipeline_engines())["stt"]:
                    raise
                log.warning("OpenAI (Spracherkennung) ausgefallen, Home Assistant übernimmt diesen Satz")
                provider = "ha"
        if provider == "ha":
            try:
                return await self.ha.pipeline_stt(pcm, rate)  # type: ignore[union-attr]
            except HaApiError as exc:
                log.warning("Spracherkennung über Home Assistant fehlgeschlagen: %s", exc)
                raise VoiceError(tr("Die Spracherkennung von Home Assistant antwortet nicht. Läuft das Add-on „Whisper“?")) from None
        raise VoiceError(tr("Es ist keine Spracherkennung eingerichtet. Trage in der Add-on-Konfiguration unter „Sprechen mit der KI“ einen OpenAI-Schlüssel ein oder richte in Home Assistant unter Sprachassistenten eine Spracherkennung ein."))

    async def _openai_stt(self, wav: bytes) -> str:
        data: dict[str, Any] = {"model": STT_MODEL, "languages[]": [self.language], "response_format": "json"}
        if self.name:
            data["keywords[]"] = [self.name]  # der Name der KI wird sonst gern falsch verstanden
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=httpx.Timeout(REQUEST_TIMEOUT, connect=10)) as client:
                response = await client.post(
                    f"{OPENAI_URL}/transcriptions",
                    headers={"Authorization": f"Bearer {self.openai_key}"},
                    data=data,
                    files={"file": ("aufnahme.wav", wav, "audio/wav")},
                )
        except (httpx.HTTPError, TimeoutError) as exc:
            log.warning("OpenAI (Spracherkennung) nicht erreichbar: %s", type(exc).__name__)
            raise VoiceError(tr("Die Spracherkennung ist gerade nicht erreichbar.")) from None
        if response.status_code != 200:
            raise _openai_failure(response)
        try:
            return str(response.json().get("text") or "").strip()
        except (ValueError, AttributeError):
            raise VoiceError(tr("Die Spracherkennung hat eine unlesbare Antwort geliefert.")) from None

    # ------------------------------------------------------------ Sprachausgabe

    async def speak(self, text: str, gender: str = DEFAULT_GENDER) -> tuple[bytes, str]:
        """Text über Home Assistant sprechen lassen: ``(Ton, Medientyp)``. Ohne Sprachausgabe dort spricht das Gerät."""
        text = " ".join(text.split())[:MAX_SPEAK_CHARS]
        if not text:
            raise VoiceError(tr("Kein Text zum Vorlesen."))
        if not await self._has_tts():
            raise VoiceError(tr("Die Stimme kommt vom Gerät."))
        profile = await self._tts_profile()
        voice = pick_voice(profile["voices"], profile["voice"], gender)
        try:
            if voice:
                return await self.ha.tts_speak(text, profile["engine"], profile["language"], voice)  # type: ignore[union-attr]
            return await self.ha.pipeline_tts(text)  # type: ignore[union-attr]
        except HaApiError as exc:
            log.warning("Sprachausgabe über Home Assistant fehlgeschlagen: %s", exc)
            raise VoiceError(tr("Die Sprachausgabe von Home Assistant antwortet nicht. Läuft das Add-on „Piper“?")) from None

    # ------------------------------------------------------------ Schneller Pfad

    async def quick_command(self, text: str, level: str) -> QuickResult | None:
        """Satz von Home Assistant selbst ausführen lassen. ``None`` = nicht verstanden oder nicht erlaubt: die KI übernimmt."""
        if self.ha is None or RANK.get(level, 0) < RANK["execute"]:
            return None
        text = " ".join(text.split())
        if not text or len(text) > MAX_TEXT_CHARS:
            return None
        try:
            debug = await self.ha.call({"type": "conversation/agent/homeassistant/debug", "sentences": [text], "language": self.language})
        except HaApiError as exc:
            log.info("Probelauf der Satzerkennung nicht möglich: %s", exc)
            return None  # ohne Probelauf keine Prüfung der Zielgeräte: lieber die KI mit ihren Regeln
        results = (debug or {}).get("results") if isinstance(debug, dict) else None
        match = results[0] if isinstance(results, list) and results else None
        if not isinstance(match, dict) or not match.get("match"):
            return None
        raw_targets = match.get("targets") if isinstance(match.get("targets"), dict) else {}
        targets = [str(entity) for entity, info in raw_targets.items() if isinstance(info, dict) and info.get("matched")]
        try:
            if await self._sensitive(targets):
                return QuickResult(tr("Das geht per Sprache nicht. Türen, Schlösser und Alarmanlagen bediene ich nur getippt im Chat."), blocked=True, targets=targets)
            result = await self.ha.call({"type": "conversation/process", "text": text, "language": self.language, "agent_id": HA_AGENT}, timeout=20)
        except HaApiError as exc:
            log.info("Satz konnte nicht über Home Assistant ausgeführt werden: %s", exc)
            return None
        response = (result or {}).get("response") if isinstance(result, dict) else None
        if not isinstance(response, dict) or response.get("response_type") not in ("action_done", "query_answer"):
            return None
        speech = str((((response.get("speech") or {}).get("plain") or {}).get("speech")) or "").strip()
        return QuickResult(speech or tr("Erledigt."), targets=targets)

    async def _sensitive(self, targets: list[str]) -> bool:
        """Heikles Zielgerät dabei? Schlösser, Alarm und Sirenen immer; Abdeckungen, wenn sie Tür, Tor oder Garage sind."""
        domains = {entity.split(".", 1)[0] for entity in targets}
        if domains & SENSITIVE_DOMAINS_ALWAYS:
            return True
        covers = {entity for entity in targets if entity.startswith("cover.")}
        if not covers:
            return False
        states = await self.ha.call({"type": "get_states"}) or []  # type: ignore[union-attr]
        classes = {s.get("entity_id"): (s.get("attributes") or {}).get("device_class") for s in states if isinstance(s, dict)}
        return any(classes.get(entity) in DOOR_CLASSES for entity in covers)
