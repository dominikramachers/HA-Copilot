"""Modus „Auto“: wählt je Nachricht Anbieter und Modell nach Art und Anspruch der Anfrage.

Drei Stufen: leicht, normal und anspruchsvoll. Bei Claude ist „leicht“ Haiku, „normal“ und „anspruchsvoll“ das in der App
eingestellte Modell (meist Sonnet); bei OpenAI (nur wenn eingeschaltet) ist „leicht“ das erste und „normal“ und
„anspruchsvoll“ das mittlere Modell aus ``chat.openai_models`` (Reihenfolge klein → groß). **Auto nimmt nie ein teures Modell**
(Opus und größer, bei OpenAI das letzte der Liste): Die Einstufung beruht nur auf Merkmalen der Nachricht, schätzt den Aufwand
also grob, und ein teures Modell würde das Kontingent bei einer Fehleinschätzung schnell aufbrauchen. Wer Opus will, wählt es
im Chat oder als Standardmodell.

Programmieren, Technik und das Smarthome bleiben bei Claude; Texte schreiben, Fragen und Alltägliches gehen an OpenAI, wenn
es eingeschaltet ist. Die Wahl kostet keinen zusätzlichen Aufruf der KI.

Ist ein Limit aufgebraucht, weicht Auto auf das nächste verfügbare, günstigere Modell aus (``apply_limits``): Sonnet →
Haiku, wenn das Wochenlimit für Sonnet erreicht ist; OpenAI, wenn das Sitzungs- oder Wochenlimit des Claude-Abos erreicht ist;
Claude, wenn das Monatslimit bei OpenAI erreicht ist. Der Aufrufer zeigt dazu einen Hinweis.

Ein persönliches Standardmodell und eine Wahl im Chat gehen Auto vor (das entscheidet ``main``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

LIGHT, NORMAL, STRONG = 0, 1, 2
LEVEL_NAMES = ("leicht", "normal", "anspruchsvoll")

# Kurze Rückfragen im laufenden Chat („ja, mach das“) behalten die Stufe der vorigen Antwort
FOLLOW_UP_CHARS = 300
LIGHT_MAX_CHARS = 160
STRONG_MIN_CHARS = 1500

_DOC_MIMES = ("application/pdf", "officedocument", "msword", "ms-excel", "ms-powerpoint", "opendocument")

_STRONG_WORDS = re.compile(
    r"\b("
    r"analysier\w*|analyse\w*|konzept\w*|architektur\w*|entw[iu]rf\w*|refaktor\w*|refactor\w*|"
    r"debug\w*|fehlersuche|troubleshoot\w*|ursache\w*|root cause|"
    r"strategie\w*|projektplan\w*|migrier\w*|migration\w*|sicherheitspr[üu]f\w*|audit\w*|"
    r"code ?review|review|optimier\w*|bewerte\w*|vergleich\w*|gegen[üu]berstell\w*|"
    r"implementier\w*|programmier\w*|"
    r"analy[sz]e|design|architecture|strategy|implement\w*|compare|evaluate|investigate"
    r")\b",
    re.IGNORECASE,
)
_CODE_WORDS = re.compile(
    r"\b(skript|script|funktion|function|klasse|class|regex|yaml|json|python|javascript|typescript|bash|sql|"
    r"automation\w*|blueprint\w*|template\w*|jinja|dashboard\w*)\b",
    re.IGNORECASE,
)
# Technik und Programmieren: bleibt bei Claude
_TECH_WORDS = re.compile(
    r"\b("
    r"code|coden|programm\w*|entwickl\w*|skript\w*|script\w*|funktion\w*|klasse\w*|regex|yaml|json|python|javascript|typescript|bash|"
    r"powershell|sql|html|css|api|apis|sdk|docker\w*|container\w*|linux|server\w*|firewall\w*|netzwerk\w*|vlan\w*|dns|vpn|"
    r"automation\w*|blueprint\w*|template\w*|jinja|dashboard\w*|entit[äa]t\w*|integration\w*|add-?on\w*|home assistant|zigbee\w*|"
    r"konnektor\w*|mcp|git|github|commit\w*|pull request|deploy\w*|debug\w*|fehlermeldung\w*|log|logs|stacktrace|traceback|"
    r"refaktor\w*|refactor\w*|bug\w*|kompilier\w*|install\w*|konfigur\w*|config\w*|backup\w*|veeam|unifi|zabbix|"
    r"function|class|compile|configure|network|code review"
    r")\b",
    re.IGNORECASE,
)
# Bedienung des Smarthomes: bleibt bei Claude (schnell, im Abo, mit den Werkzeugen für Home Assistant erprobt)
_HOME_WORDS = re.compile(
    r"\b(licht\w*|lampe\w*|heizung\w*|thermostat\w*|rollladen|rollläden|rollo\w*|steckdose\w*|schalte\w*|ventilator\w*|"
    r"temperatur\w*|wie warm|wie kalt|saugroboter|staubsauger|tür|türen|haustür\w*|fenster|alarmanlage|"
    r"light\w*|lamp\w*|heating|thermostat|blind\w*|socket\w*|vacuum|door\w*|scene\w*)\b",
    re.IGNORECASE,
)
# Mehrere Aufgaben in einer kurzen Nachricht („Mach X. Außerdem Y“, Aufzählung): nie „leicht“ (ab 0.69.5)
_MULTI_PART = re.compile(r"(^\s*(\d+[.)]|[-*•])\s)|([.!?]\s+\S)|\b(außerdem|ausserdem|zusätzlich|danach|anschließend|sowie|und dann|und außerdem|also|additionally|afterwards|and then)\b", re.IGNORECASE | re.MULTILINE)
_LIGHT_WORDS = re.compile(
    r"^\s*(hallo|hi|hey|moin|servus|guten (morgen|tag|abend)|danke\w*|thx|thanks|ok(ay)?|super|passt|"
    r"schalte?|mach|stell\w*|dimm\w*|öffne|schließe?|starte?|stopp\w*|"
    r"wie spät|wie viel uhr|welcher tag|wie (warm|kalt|ist das wetter)|ist (das|die|der)|sind (die|alle)|"
    r"turn|switch|set|what time|how warm|is the)\b",
    re.IGNORECASE,
)


# Modellfamilien, die Auto nie wählt (teuer, und die Einstufung nach Merkmalen der Nachricht ist nur eine grobe Schätzung)
EXPENSIVE_FAMILIES = ("opus", "fable", "mythos")
# Wochenlimits des Claude-Abos je Modellfamilie; jedes andere erreichte Limit (Sitzung, Woche, Zusatznutzung) sperrt alle Modelle
FAMILY_WINDOWS = {"seven_day_sonnet": "sonnet", "seven_day_opus": "opus"}


def family_of(model: str) -> str:
    """Modellfamilie einer Claude-Kennung: ``claude-sonnet-5-5`` → ``sonnet`` (``""`` bei allem anderen)."""
    match = re.match(r"^(?:claude-)?(sonnet|haiku|opus|fable|mythos)(?:-|$)", model or "")
    return match.group(1) if match else ""


def is_expensive(model: str) -> bool:
    return family_of(model) in EXPENSIVE_FAMILIES


@dataclass(frozen=True)
class Tiers:
    """Die Modelle, zwischen denen Auto wählt: ein leichtes und ein normales (für „normal“ und „anspruchsvoll“)."""

    light: str
    normal: str

    @classmethod
    def from_choices(cls, normal: str, choices: list[str]) -> Tiers:
        claude = [m for m in choices if m.startswith("claude-")]

        def find(family: str) -> str | None:
            return next((m for m in claude if family_of(m) == family), None)

        if is_expensive(normal):  # als Standard der App eingestellt, aber Auto nimmt nie ein teures Modell
            normal = find("sonnet") or find("haiku") or normal
        return cls(light=find("haiku") or normal, normal=normal)

    def model(self, level: int) -> str:
        return self.light if level <= LIGHT else self.normal


def _is_document(meta: dict) -> bool:
    if meta.get("kind") in ("pdf", "word", "excel", "powerpoint"):
        return True
    mime = str(meta.get("mime") or meta.get("type") or "").lower()
    name = str(meta.get("name") or "").lower()
    return any(m in mime for m in _DOC_MIMES) or name.endswith((".pdf", ".docx", ".xlsx", ".pptx", ".odt", ".ods"))


def level_for(
    text: str,
    *,
    attachments: list[dict] | None = None,
    effort: str = "medium",
    research: bool = False,
    in_chat: bool = False,
    previous: int | None = None,
) -> int:
    """Stufe einer Nachricht (``LIGHT``, ``NORMAL``, ``STRONG``).

    ``in_chat`` = es gibt schon Verlauf; ``previous`` = von Auto zuletzt gewählte Stufe in diesem Chat.
    """
    files = attachments or []
    # Eingefügter Text (als Anhang gezeigt) gehört zur Nachricht selbst und zählt bei der Länge mit
    pasted = [f for f in files if f.get("pasted")]
    text = "\n".join([text or "", *(str(f.get("text") or "") for f in pasted)])
    files = [f for f in files if not f.get("pasted")]
    stripped = text.strip()
    code_blocks = text.count("```") // 2
    code_lines = sum(len(block.splitlines()) for block in text.split("```")[1::2])
    docs = sum(1 for f in files if _is_document(f))

    if research or effort == "high":
        level = STRONG
    elif len(stripped) >= STRONG_MIN_CHARS or code_lines >= 40 or docs >= 2:
        level = STRONG
    elif _STRONG_WORDS.search(stripped) and (len(stripped) > 60 or code_blocks or files):
        level = STRONG
    elif (
        not files
        and not code_blocks
        and len(stripped) <= LIGHT_MAX_CHARS
        and stripped.count("\n") < 2
        and not _CODE_WORDS.search(stripped)
        and not _STRONG_WORDS.search(stripped)
        and not _MULTI_PART.search(stripped)
        and (_LIGHT_WORDS.search(stripped) or effort == "low" or len(stripped) <= 40)
    ):
        level = LIGHT
    else:
        level = NORMAL

    # Kurze Antworten im laufenden Chat („ja, so machen“, „und jetzt die Küche“) bleiben auf der Stufe davor
    if in_chat and previous is not None and len(stripped) < FOLLOW_UP_CHARS and not files:
        level = max(level, previous)
    return level


def openai_tiers(models: list[str]) -> Tiers | None:
    """Stufen bei OpenAI aus der eingestellten Liste (klein → groß); ``None`` ohne OpenAI-Modelle.

    Das letzte (größte, teuerste) Modell der Liste nimmt Auto nie; mit nur ein oder zwei Modellen gilt das erste für alles."""
    gpt = [m for m in models if m and not m.startswith("claude-")]
    if not gpt:
        return None
    return Tiers(light=gpt[0], normal=gpt[(len(gpt) - 1) // 2] if len(gpt) > 2 else gpt[0])


def is_technical(text: str, attachments: list[dict] | None = None) -> bool:
    """Programmieren, Technik oder Smarthome: das bleibt bei Claude."""
    text = text or ""
    if "```" in text or _TECH_WORDS.search(text) or _HOME_WORDS.search(text):
        return True
    return any(str(f.get("name") or "").lower().endswith((".py", ".js", ".ts", ".yaml", ".yml", ".json", ".sh", ".ps1", ".sql", ".log", ".conf"))
               for f in attachments or [])


@dataclass(frozen=True)
class Choice:
    model: str
    level: int
    provider: str  # claude oder openai
    wanted: str = ""  # nur nach ``apply_limits``: das Modell, das Auto ohne das Limit gewählt hätte
    limit: str = ""  # nur nach ``apply_limits``: ``family`` (Wochenlimit der Modellfamilie), ``claude`` (Abo-Limit), ``openai`` (Monatslimit)


@dataclass(frozen=True)
class Blocked:
    """Was gerade nicht geht: erreichte Limits des Claude-Abos und das Monatslimit bei OpenAI."""

    claude: bool = False  # Sitzungs- oder Wochenlimit des Abos: kein Claude-Modell
    families: frozenset[str] = frozenset()  # Modellfamilien mit eigenem erreichten Wochenlimit (sonnet, opus)
    openai: bool = False  # Monatslimit bei OpenAI erreicht

    @classmethod
    def from_limits(cls, limits: list[dict], *, openai: bool = False) -> Blocked:
        """Aus ``LimitState.current()``: nur Limits mit Status ``rejected`` (erreicht) zählen, Warnungen nicht."""
        families = {FAMILY_WINDOWS[i["type"]] for i in limits if i.get("status") == "rejected" and i.get("type") in FAMILY_WINDOWS}
        claude = any(i.get("status") == "rejected" and i.get("type") not in FAMILY_WINDOWS for i in limits)
        return cls(claude=claude, families=frozenset(families), openai=openai)


def apply_limits(choice: Choice, claude: Tiers, openai: Tiers | None, blocked: Blocked) -> Choice:
    """Weicht auf das nächste verfügbare, günstigere Modell aus, wenn für die Wahl von ``route`` ein Limit erreicht ist.

    Nie nach oben: Sonnet → Haiku, nie zu Opus. Ist nichts mehr verfügbar (alles gesperrt), bleibt die Wahl unverändert und
    der Fehler des Anbieters erscheint wie sonst auch. ``limit`` nennt den ersten Grund des Wechsels."""
    model, provider, reason = choice.model, choice.provider, ""
    if provider == "openai" and blocked.openai:
        model, provider, reason = claude.model(choice.level), "claude", "openai"
    if provider == "claude":
        if blocked.claude:
            if openai is not None and not blocked.openai:
                model, provider, reason = openai.model(choice.level), "openai", reason or "claude"
        elif family_of(model) in blocked.families:
            cheaper = claude.light
            if cheaper != model and family_of(cheaper) not in blocked.families:
                model, reason = cheaper, reason or "family"
            elif openai is not None and not blocked.openai:
                model, provider, reason = openai.model(choice.level), "openai", reason or "claude"
    if model == choice.model:
        return choice
    return replace(choice, model=model, provider=provider, wanted=choice.model, limit=reason)


def route(
    text: str,
    claude: Tiers,
    openai: Tiers | None = None,
    *,
    attachments: list[dict] | None = None,
    effort: str = "medium",
    research: bool = False,
    in_chat: bool = False,
    previous: tuple[int, str] | None = None,
) -> Choice:
    """Anbieter und Modell für eine Nachricht im Modus Auto.

    ``openai`` = Stufen bei OpenAI, nur wenn eingeschaltet und das Monatslimit nicht erreicht ist.
    ``previous`` = (Stufe, Anbieter) der vorigen Auto-Antwort in diesem Chat.
    """
    prev_level, prev_provider = previous if previous else (None, None)
    level = level_for(text, attachments=attachments, effort=effort, research=research, in_chat=in_chat, previous=prev_level)
    pasted = " ".join(str(f.get("text") or "") for f in attachments or [] if f.get("pasted"))
    technical = is_technical(f"{text or ''} {pasted}", attachments)
    provider = "openai" if openai is not None and not technical and not research else "claude"
    # Kurze Folgenachrichten bleiben beim Anbieter davor („ja, mach das so“ nach einer Programmieraufgabe bleibt bei Claude)
    short_follow_up = in_chat and prev_provider and len((text or "").strip()) < FOLLOW_UP_CHARS and not [f for f in attachments or [] if not f.get("pasted")]
    if short_follow_up and not technical:
        provider = prev_provider if (prev_provider == "claude" or openai is not None) else "claude"
    tiers = openai if provider == "openai" and openai is not None else claude
    return Choice(tiers.model(level), level, "openai" if tiers is openai else "claude")


class AutoMemory:
    """Merkt sich je Chat Stufe und Anbieter der letzten Auto-Antwort und welchen Limit-Hinweis die Person schon sah
    (nur im Arbeitsspeicher, begrenzt)."""

    def __init__(self, limit: int = 2000) -> None:
        self._levels: dict[tuple[str, str], tuple[int, str]] = {}
        self._noted: dict[tuple[str, str], tuple[str, str]] = {}
        self._limit = limit

    def get(self, key: tuple[str, str]) -> tuple[int, str] | None:
        """(Stufe, Anbieter) der zuletzt von Auto gewählten Antwort in diesem Chat."""
        return self._levels.get(key)

    def set(self, key: tuple[str, str], level: int, provider: str = "claude") -> None:
        self._levels.pop(key, None)
        self._levels[key] = (level, provider)
        while len(self._levels) > self._limit:
            self._levels.pop(next(iter(self._levels)))

    def forget(self, key: tuple[str, str]) -> None:
        self._levels.pop(key, None)
        self._noted.pop(key, None)

    def limit_noted(self, key: tuple[str, str], choice: Choice) -> bool:
        """Gab es für genau diesen Ausweichfall in diesem Chat schon einen Hinweis? (Ohne Limit: immer ``True``, nichts zu zeigen.)"""
        if not choice.limit:
            self._noted.pop(key, None)  # Limit vorbei: beim nächsten Mal wieder hinweisen
            return True
        return self._noted.get(key) == (choice.model, choice.limit)

    def note_limit(self, key: tuple[str, str], choice: Choice) -> None:
        self._noted.pop(key, None)
        self._noted[key] = (choice.model, choice.limit)
        while len(self._noted) > self._limit:
            self._noted.pop(next(iter(self._noted)))
