"""HA Copilot: Profile, Chat-Verwaltung, Streaming-Antworten; Zugang über HA-Ingress und über die Domain (Entra)."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import functools
import hashlib
import html
import ipaddress
import json
import logging
import os
import re
import secrets
import signal
import socket
import sqlite3
import time
import weakref
from dataclasses import dataclass, field
from urllib.parse import quote
from datetime import datetime, timedelta, timezone
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Annotated, Literal

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from starlette.datastructures import Headers
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .backend import (
    BackendError,
    ChatBackend,
    ClaudeSdkBackend,
    EchoBackend,
    scrub_environment,
)
from .backend_openai import OpenAIBackend
from .backend_router import RouterBackend
from . import attachments as filelib, compact, safety
from . import news as newslib
from . import autoroute, quotes
from . import research as researchlib
from . import styles as stylelib
from . import artifacts as artifactlib
from . import usage as usagelib
from . import i18n
from .i18n import tr
from .mermaid_frame import FRAME_HEADERS as MERMAID_HEADERS, page as mermaid_page
from .previews import FRAME_HEADERS as PREVIEW_HEADERS, PAGE as PREVIEW_PAGE
from .branding import Branding
from .config import (
    BRANDING_DIR,
    DB_PATH,
    HA_REST_URL,
    HA_WEBSOCKET_URL,
    SNAPSHOT_DIR,
    SUPERVISOR_TOKEN,
    AUTO_MODEL,
    Profile,
    Settings,
    load_settings,
    model_label,
    provider_of,
)
from .ha_client import HaApi, HaApiError
from . import knowledge as knowlib
from . import projectfiles as pfiles
from . import skills as skilllib
from . import skills_github
from . import plugins as pluginlib
from . import plugins_github
from . import package_catalog
from . import memory_import as memlib
from .context_tools import (
    CONTENT_MAX, RESERVED_TEXT, TOPIC_MAX, ContextToolbox, _RESERVED, _SECRET,
)
from .context_tools import is_ai_note as context_is_ai_note
from .ha_tools import HaToolbox, ToolError
from .images import IMAGES_NOTE, ImageService, ImageToolbox
from .outbox import DESIGN_NOTE, FILES_NOTE, MAX_PROFILE_BYTES, OutboxToolbox, clean_name
from .sandbox import SANDBOX_NOTE, SandboxToolbox
from . import filepages, filepreview
from . import exporter
from . import limits as limitlib
from . import notifier as notifierlib
from . import schedule as sched
from .scheduler import NOTIFY_MODES, PROMPT_MAX, NAME_MAX, Scheduler, plain_excerpt
from .questions import QUESTIONS_NOTE, QuestionToolbox
from .ha_practice import NOTE as HA_PRACTICE_NOTE
from .taskcheck import TASKS_NOTE, TaskState, TaskToolbox
from .web_tools import WEB_NOTE, WebToolbox
from . import voice as voicelib
from . import live as livelib
from . import voice_brain
from .voice import VoiceError, VoiceService
from .github_accounts import AccountError, GithubAccounts
from . import connector_catalog, connector_icons
from .connectors import ConnectorError, ConnectorService, ConnectorToolbox
from .vault import Vault
from . import servers as serverlib
from .server_autoupdate import result_title
from .server_routes import register_server_routes
from .server_tools import ServerToolbox
from .github_tools import GITHUB_NOTE, GITHUB_OFF_NO_TOKEN, GITHUB_OFF_NOTE, GithubToolbox, level_text as github_level_text
from .ha_scan import OverviewScanner
from .changes import Journal
from .house import HouseCheck, headline as house_headline
from .house_routes import register_house_routes
from .house_updates import UpdateAdvisor
from .db import DESCRIPTION_MAX, INSTRUCTIONS_MAX, Store
from .ha_login import HaLoginClient, HaLoginError
from .identity import AccessDenied, Registry, resolve_entra, resolve_ingress
from .oidc import EntraClient, OidcError, PendingLogins, pkce_pair
from .ops import Health
from . import setup_check
from .setup_check import PeerLog
from .ratelimit import RateLimiter
from . import appaccess

log = logging.getLogger("copilot")

STATIC_DIR = Path(__file__).parent / "static"
INGRESS_PORT = int(os.environ.get("COPILOT_PORT", "8099"))
PUBLIC_PORT = 8100

PROBE_COOLDOWN = 60  # Sekunden zwischen zwei „Jetzt prüfen“-Anfragen (für alle Personen zusammen)
MAX_PARALLEL = 2  # gleichzeitige KI-Anfragen insgesamt (jede startet einen eigenen Prozess)
MAX_OPEN = 4  # dazu zählen auch die Antworten, die auf die Person warten (sie belegen sonst keinen Platz)
REQUEST_TIMEOUT = 600  # Sekunden
TOOL_EXTRA_TIMEOUT = 1500  # zusätzlich, wenn die KI Home Assistant benutzen darf (Rückfragen dauern)
APPROVAL_TIMEOUT = 3600  # so lange wartet eine Rückfrage auf Antwort, danach gilt sie als abgelehnt
HA_BACKUP_DIR = DB_PATH.parent / "ha-backups"
HA_CONFIG_DIR = Path(os.environ.get("COPILOT_HA_CONFIG", "/homeassistant"))  # Konfigurationsordner von Home Assistant (map: homeassistant_config); die KI erreicht nur den Unterordner www
SERVER_DIR = DB_PATH.parent / "servers"  # Zertifizierungsstelle und Schlüssel des Server-Hubs (nur im Datenordner)
AGENT_BIN_DIR = Path(os.environ.get("COPILOT_AGENT_DIR", "/opt/copilot/agent-bin"))  # mitgelieferte Programmdateien des Server-Agenten
VAULT_PATH = DB_PATH.parent / "connector.key"  # Schlüssel der Konnektoren: im Datenordner, nicht im Config-Ordner und nicht in den Schnappschüssen
TITLE_TIMEOUT = 40  # Sekunden für den automatischen Chat-Titel
SUMMARY_TIMEOUT = 240  # Sekunden für das Zusammenfassen eines langen Verlaufs
ADVICE_TIMEOUT = 180  # Sekunden für eine Einschätzung des Update-Beraters
SWEEP_SECONDS = 1800  # Aufräumen der Zwischendateien des Claude-Programms
DELETE_WORDS = ("LÖSCHEN", "DELETE")  # eines davon muss zur Sicherheit eingetippt werden, bevor alle Chats gelöscht werden (die Oberfläche zeigt das Wort ihrer Sprache)
KEEPALIVE_SECONDS = 15  # Cloudflare trennt Verbindungen, über die ~100 s nichts fließt
SESSION_COOKIE = "__Host-ki_session"
LOGIN_COOKIE = "__Host-ki_login"
INCOGNITO_NOTE = (
    "Dies ist ein Inkognito-Chat: Du hast hier kein Gedächtnis und kannst nichts dauerhaft merken oder im Projekt ablegen; "
    "Erinnerungen der Person kennst du in diesem Chat nicht. Bittet die Person, sich etwas zu merken, sag kurz, dass das im Inkognito-Chat nicht geht "
    "und sie dafür einen normalen Chat öffnen kann. Erwähne den Inkognito-Modus sonst nicht. Aktionen in Home Assistant oder anderen Diensten, die du auf Wunsch ausführst, "
    "bleiben dort wie immer im Protokoll."
)
DEFAULT_TITLES = frozenset({"Neuer Chat", "New chat"})  # Standardtitel aus jeder Sprache gelten als „noch nicht benannt“


def default_title() -> str:
    return tr("Neuer Chat")


def _asset_version() -> str:
    """Kurzer Hash der Oberflächen-Dateien: ändert sich eine Datei, ändert sich die URL (kein veralteter Cache)."""
    digest = hashlib.sha1()
    for path in sorted(STATIC_DIR.glob("*")):
        if path.is_file():
            digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()[:10]

def denied_page(headers) -> str:
    """Ablehnungsseite. Kommt die Anfrage aus Home Assistant, zeigt sie dem Benutzer seine eigene Kennung,
    damit sie in der Add-on-Konfiguration eingetragen werden kann."""
    own_id = headers.get("x-remote-user-id", "").strip().lower()
    hint = ""
    if _HA_ID.fullmatch(own_id):
        name = html.escape(re.sub(r"[^\w.@ -]", "", headers.get("x-remote-user-name", ""))[:64])
        hint = (
            "<p>" + tr("Trage in der Add-on-Konfiguration beim Profil entweder deinen Home-Assistant-Benutzernamen")
            + (f" (<b>{name}</b>)" if name else "")
            + " " + tr("unter <code>ha_user</code> oder diese ID unter <code>ha_user_id</code> ein:") + "</p>"
            f"<p><code style='font-size:1.05rem;word-break:break-all'>{html.escape(own_id)}</code></p>"
        )
    return denied_html() + hint


def denied_html() -> str:
    return (
        f"<!doctype html><html lang='{i18n.language()}'><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        f"<title>{tr('Kein Zugriff')}</title>"
        "<body style='font-family:system-ui;padding:2rem;max-width:32rem;margin:auto'>"
        f"<h1>{tr('Kein Zugriff')}</h1><p>{tr('Dein Benutzerkonto ist für diesen Dienst nicht freigegeben.')}</p>"
    )

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), payment=(), usb=(), serial=(), bluetooth=(), microphone=(self)",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; frame-ancestors 'self'"
    ),
}


# Aktionsarten, nach denen fremde Inhalte im Chat sein können: danach fragen schreibende Werkzeuge immer nach
EXTERNAL_KINDS = ("web", "gh-read", "file-read", "skill-ext", "mcp-read", "mcp-write", "srv-read", "srv-write")  # fremde Inhalte gelesen
# Vor Änderungen auf Servern: nach diesen Inhalten gilt „im Chat immer“ nicht. Lesen auf dem Server selbst zählt nicht mit, sonst
# wäre nach jedem Blick ins Protokoll wieder zu fragen.
SERVER_FOREIGN_KINDS = tuple(k for k in EXTERNAL_KINDS if k not in ("srv-read", "srv-write"))
TAINTING_KINDS = frozenset({"read", "execute", "write", "knowledge", "gh-read", "gh-write", "web", "file-read", "skill-ext", "mcp-read", "mcp-write", "srv-read", "srv-write"})


class TitleBody(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class FileBody(BaseModel):
    name: str = Field(max_length=255)
    data: str = Field(max_length=filelib.MAX_BASE64_CHARS)  # Base64; wird nur im Arbeitsspeicher verarbeitet
    pasted: bool = False  # eingefügter langer Text (Textanhang der Person selbst, bleibt im Chat stehen)


class FileTextBody(BaseModel):
    content: str = Field(max_length=filepreview.EDIT_CHARS)


class ArtifactBody(BaseModel):
    content: str | None = Field(default=None, max_length=artifactlib.CONTENT_MAX)
    title: str | None = Field(default=None, max_length=artifactlib.TITLE_MAX)
    restore: int | None = Field(default=None, ge=1, le=100_000)  # Inhalt dieser Version als neue Version übernehmen


class ConnectorBody(BaseModel):
    scope: str | None = Field(default=None, max_length=10)
    name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=600)
    url: str | None = Field(default=None, max_length=500)
    auth: str | None = Field(default=None, max_length=10)
    mode: str | None = Field(default=None, max_length=10)
    scopes: str | None = Field(default=None, max_length=600)
    client_id: str | None = Field(default=None, max_length=300)
    client_secret: str | None = Field(default=None, max_length=600)
    clear_client_secret: bool | None = None
    shared_secret: str | None = Field(default=None, max_length=4100)
    header_name: str | None = Field(default=None, max_length=80)
    auth_params: dict[str, str] | None = None
    authorization_endpoint: str | None = Field(default=None, max_length=500)
    token_endpoint: str | None = Field(default=None, max_length=500)
    local_ok: bool | None = None
    catalog_id: str | None = Field(default=None, max_length=40)
    icon_url: str | None = Field(default=None, max_length=500)
    icon_data: str | None = Field(default=None, max_length=connector_icons.MAX_ICON_BYTES * 4 // 3 + 1024)
    icon_best_effort: bool | None = None
    clear_icon: bool | None = None


class ConnectSecretBody(BaseModel):
    secret: str = Field(default="", max_length=4100)


class OauthFinishBody(BaseModel):
    redirect_url: str = Field(min_length=1, max_length=3000)


class AccountBody(BaseModel):
    enabled: bool | None = None
    tools: dict[str, bool | Literal["allow", "ask", "block"]] | None = None  # je Werkzeug: Stufe (oder Ja/Nein wie bis 0.65)


class SeenBody(BaseModel):
    what: Literal["intro", "news"]


class SendBody(BaseModel):
    content: str = Field(default="", max_length=20000)  # leer ist erlaubt, wenn Anhänge dabei sind
    effort: Literal["low", "medium", "high"] | None = None
    model: str | None = Field(default=None, max_length=64)  # nur aus der Liste der Konfiguration; sonst gilt das Standard-Modell
    web: bool | None = None  # False = Websuche für diese Nachricht abschalten
    files: list[FileBody] = Field(default_factory=list, max_length=filelib.MAX_FILES)
    # Eine frühere eigene Frage bearbeiten: sie und alles danach werden durch diese Nachricht und die neue Antwort ersetzt.
    edit_message_id: int | None = Field(default=None, ge=1)
    # Mit ``edit_message_id``: dieselbe letzte Frage noch einmal stellen, die bisherige Antwort bleibt als Fassung erhalten (bis 10)
    regenerate: bool = False
    # Markierter Ausschnitt einer früheren Antwort, auf den sich die Nachricht bezieht (wird als Zitatblock vorangestellt, siehe quotes.py)
    quote: str | None = Field(default=None, max_length=quotes.QUOTE_MAX * 2)
    # Gesprochene Nachricht: schnelles Modell, kurze Antwort zum Vorlesen, weniger Werkzeuge, Rückfragen werden abgelehnt
    voice: bool = False
    # Deep Research für diese Nachricht (mehrstufige Recherche mit Quellenbericht, siehe research.py)
    research: bool = False
    # Schreibstil dieses Chats: '' = Standard der Person, "none" = ohne Stil, "preset:…" oder Kennung eines eigenen Stils; None = unverändert
    style: str | None = Field(default=None, max_length=40)


class _Declined(Exception):
    """Die Person hat eine Rückfrage vor dem Start der Antwort abgelehnt (z. B. Monatslimit für ChatGPT)."""


class AnswerVersionBody(BaseModel):
    index: int = Field(ge=1, le=Store.VERSIONS_MAX)


class StyleBody(BaseModel):
    name: str = Field(min_length=1, max_length=stylelib.NAME_MAX)
    description: str = Field(default="", max_length=stylelib.DESC_MAX)
    instructions: str = Field(min_length=1, max_length=stylelib.STYLE_MAX)


class StyleLearnBody(BaseModel):
    text: str = Field(min_length=1, max_length=stylelib.LEARN_MAX)


class StyleDefaultBody(BaseModel):
    style: str = Field(default="", max_length=40)


# Hintergrund-Muster der Oberfläche (Einstellungen → Allgemein → Design); die Muster selbst zeichnet das Stylesheet.
DESIGNS = ("dots", "hex", "plus", "plain")
DEFAULT_DESIGN = "dots"


class VoicePrepareBody(BaseModel):
    chat_id: str | None = Field(default=None, max_length=64)
    web: bool | None = None


class VoiceLiveBody(BaseModel):
    sdp: str = Field(min_length=10, max_length=livelib.MAX_SDP)


class VoiceLiveSessionBody(BaseModel):
    session: str = Field(min_length=1, max_length=200)


class VoiceLiveEndBody(VoiceLiveSessionBody):
    reason: str = Field(pattern=r"^(quiet|limit|closed|hidden|connection|remote|aborted)$")
    confirmed: bool = False
    seconds: float | None = Field(default=None, ge=0, le=100_000)


class VoiceGenderBody(BaseModel):
    gender: str = Field(max_length=8)


class DesignBody(BaseModel):
    design: str = Field(default=DEFAULT_DESIGN, max_length=16)


# Zuletzt gesehenes Home-Assistant-Theme einer Person: nur diese Variablen und nur Farbwerte werden gemerkt
# (siehe static/theme-init.js, HA_VARS). Gilt beim Zugriff ohne Home Assistant, z. B. über die Domain.
HA_LOOK_VARS = (
    "primary-color", "primary-background-color", "card-background-color", "sidebar-background-color",
    "primary-text-color", "secondary-text-color", "text-primary-color", "error-color", "warning-color",
)
_COLOR_VALUE = re.compile(r"^(#[0-9a-fA-F]{3,8}|(?:rgb|hsl)a?\([0-9a-zA-Z .,%/+-]{3,60}\)|[a-zA-Z]{3,24})$")


class HaLookBody(BaseModel):
    mode: str = Field(max_length=8)
    vars: dict[str, str] = Field(default_factory=dict, max_length=len(HA_LOOK_VARS))


class DefaultModelBody(BaseModel):
    model: str = Field(default="", max_length=64)  # '' oder "auto" = das in der App eingestellte Modell


class CreateChatBody(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    project_id: str | None = Field(default=None, max_length=64)
    voice: bool = False  # Sprachgespräch außerhalb eines Chats: steht nicht in der Chatliste
    incognito: bool = False  # Inkognito-Chat: nichts bleibt zurück (kein Gedächtnis, keine Liste, wird beim Schließen gelöscht)


class ShareBody(BaseModel):
    mode: Literal["instance", "public"]
    expires_days: Literal[0, 7, 30] | None = None  # Gültigkeit des Links; 0 = läuft nie ab


class ShareOpenBody(BaseModel):
    token: str = Field(min_length=1, max_length=600)  # der Link oder nur sein Code


class ShareModeBody(BaseModel):
    mode: Literal["instance", "public"]


class VoiceTextBody(BaseModel):
    text: str = Field(min_length=1, max_length=voicelib.MAX_SPEAK_CHARS)


class VoiceTimingBody(BaseModel):
    """Zeiten einer Sprachrunde in Millisekunden, wie die Oberfläche sie gemessen hat (nur zum Protokollieren)."""

    path: str = Field(pattern=r"^(quick|ai)$")
    stt_ms: int | None = Field(default=None, ge=0, le=600_000)    # Aufnahme hochladen bis Text da
    answer_ms: int | None = Field(default=None, ge=0, le=600_000)  # Text da bis erster Antworttext (Schnellpfad: bis Antwort)
    first_sound_ms: int | None = Field(default=None, ge=0, le=600_000)  # Antworttext bis erster Ton
    total_ms: int | None = Field(default=None, ge=0, le=600_000)   # Text da bis Ende der Antwort
    sentences: int | None = Field(default=None, ge=0, le=500)


class PresenceBody(BaseModel):
    """Meldung der Oberfläche: dieses Gerät (``client``) sieht gerade diesen Chat an (``chat_id``) oder keinen (``null``)."""

    client: str = Field(min_length=4, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    chat_id: str | None = Field(default=None, max_length=64)


class NotifyBody(BaseModel):
    enabled: bool
    devices: list[str] = Field(default_factory=list, max_length=20)


class PatchChatBody(BaseModel):
    """Teiländerung eines Chats; nicht mitgeschickte Felder bleiben unverändert (``project_id: null`` nimmt den Chat aus dem Projekt)."""

    title: str | None = Field(default=None, min_length=1, max_length=120)
    pinned: bool | None = None
    archived: bool | None = None  # True = ins Archiv (nimmt die Anheftung weg), False = zurück in die Liste
    unread: bool | None = None
    project_id: str | None = Field(default=None, max_length=64)
    keep: bool | None = None  # True = Sprachgespräch als normalen Chat behalten (erscheint in der Chatliste)
    take_context: Literal["move", "copy"] | None = None  # mit project_id: Notizen und Gedächtnis dieses Chats ins neue Projekt verschieben oder kopieren


class ProjectBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)


class PatchProjectBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    pinned: bool | None = None
    instructions: str | None = Field(default=None, max_length=INSTRUCTIONS_MAX)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX)


class DeleteChatsBody(BaseModel):
    confirm: str = Field(default="", max_length=40)


class ScheduleBody(BaseModel):
    name: str = Field(min_length=1, max_length=NAME_MAX)
    prompt: str = Field(min_length=1, max_length=PROMPT_MAX)
    freq: str = Field(max_length=12)
    at: str = Field(max_length=5)
    days: str = Field(default="", max_length=40)
    enabled: bool = True
    model: str = Field(default="", max_length=64)
    web: bool = True
    notify: str = Field(default="chat", max_length=8)


class PatchScheduleBody(BaseModel):
    """Teiländerung; nicht mitgeschickte Felder bleiben unverändert."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX)
    prompt: str | None = Field(default=None, min_length=1, max_length=PROMPT_MAX)
    freq: str | None = Field(default=None, max_length=12)
    at: str | None = Field(default=None, max_length=5)
    days: str | None = Field(default=None, max_length=40)
    enabled: bool | None = None
    model: str | None = Field(default=None, max_length=64)
    web: bool | None = None
    notify: str | None = Field(default=None, max_length=8)


SMALL_BODY_BYTES = 128 * 1024  # alle Anfragen außer dem Senden mit Dateien
SEND_PATH = re.compile(r"^/api/chats/[^/]+/send$")
ARTIFACT_PATH = re.compile(r"^/api/artifacts/[0-9a-f]{12}$")
ARTIFACT_BODY_BYTES = 1_400_000  # CONTENT_MAX Zeichen, im Anfragetext als JSON mit Maskierungen
FILE_TEXT_PATH = re.compile(r"^/api/files/[0-9a-f]{32}/text$")
KNOWLEDGE_PATH = re.compile(r"^/api/projects/[^/]+/knowledge$")
KNOWLEDGE_BODY_BYTES = knowlib.MAX_BASE64_CHARS + 64 * 1024
SKILLS_PATH = re.compile(r"^/api/skills(/preview)?$")
PLUGINS_PATH = re.compile(r"^/api/plugins/import$")
PLUGINS_BODY_BYTES = int(plugins_github.MAX_BYTES * 4 / 3) + 128 * 1024  # ZIP aus dem GitHub-Abruf als Base64
CONNECTORS_PATH = re.compile(r"^/api/connectors(/\d+)?$")
MEMORY_IMPORT_PATH = re.compile(r"^/api/memory/import(/preview)?$")
CONNECTORS_BODY_BYTES = connector_icons.MAX_ICON_BYTES * 4 // 3 + 64 * 1024  # Logo als Base64 im Anfragetext
VOICE_PATH = re.compile(r"^/api/voice/transcribe$")


class BodyLimit:
    """Begrenzt die Größe von Anfragetexten, bevor sie gelesen werden (reines ASGI).

    Nur nachweislich angemeldete Anfragen dürfen beim Senden bis zur Dateigrenze groß sein; alles andere bleibt klein.
    Ob jemand angemeldet ist, entscheidet ``signed_in`` (Ingress: Anfrage vom HA-Proxy mit Benutzer-Kennung;
    Domain: gültige Sitzung). Ein bloßer Cookie-Name oder Header genügt nicht.
    """

    def __init__(self, app, signed_in: Callable[[dict], bool] | None = None) -> None:
        self.app = app
        self.signed_in = signed_in or (lambda scope: False)

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH", "DELETE"):
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        limit = SMALL_BODY_BYTES
        big = (
            filelib.MAX_BODY_BYTES if SEND_PATH.match(scope["path"])
            else ARTIFACT_BODY_BYTES if ARTIFACT_PATH.match(scope["path"])
            else ARTIFACT_BODY_BYTES if FILE_TEXT_PATH.match(scope["path"])
            else KNOWLEDGE_BODY_BYTES if KNOWLEDGE_PATH.match(scope["path"])
            else skilllib.MAX_BASE64_CHARS + 64 * 1024 if SKILLS_PATH.match(scope["path"])
            else PLUGINS_BODY_BYTES if PLUGINS_PATH.match(scope["path"])
            else CONNECTORS_BODY_BYTES if CONNECTORS_PATH.match(scope["path"])
            else memlib.MAX_BASE64_CHARS + 64 * 1024 if MEMORY_IMPORT_PATH.match(scope["path"])
            else voicelib.MAX_AUDIO_BYTES if VOICE_PATH.match(scope["path"])
            else 0
        )
        if big and self.signed_in(scope):  # nur dann prüfen (Datenbankzugriff), wenn die Grenze davon abhängt
            limit = big
        try:
            declared = int(headers.get(b"content-length", b"0") or 0)
        except ValueError:
            declared = limit + 1
        if declared > limit:
            await JSONResponse({"detail": tr("Die Anfrage ist zu groß.")}, status_code=413)(scope, receive, send)
            return
        seen = 0

        async def limited():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    return {"type": "http.disconnect"}  # ohne Content-Length: Verbindung als abgebrochen behandeln
            return message

        await self.app(scope, limited, send)


class CollapseSlashes:
    """Fasst mehrfache Schrägstriche im Pfad zusammen.

    Der HA-Ingress ruft das Add-on je nach Konfiguration mit ``//`` oder ``//static/...``
    statt ``/`` auf. Ohne diese Normalisierung findet das Routing dafür keine Route.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] in ("http", "websocket") and "//" in scope["path"]:
            scope = dict(scope)
            scope["path"] = re.sub(r"/{2,}", "/", scope["path"])
            if scope.get("raw_path"):
                scope["raw_path"] = re.sub(rb"/{2,}", b"/", scope["raw_path"])
        await self.app(scope, receive, send)


class SecurityHeaders:
    """Sicherheits-Header für jede Antwort (reines ASGI, damit Streaming nicht gepuffert wird)."""

    def __init__(self, app, headers: dict[str, str] | None = None) -> None:
        self.app = app
        self.headers = headers or SECURITY_HEADERS

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        no_store = scope["path"].startswith(("/api/", "/auth/"))
        revalidate = scope["path"].startswith(("/static/", "/branding/"))

        async def wrapped(message) -> None:
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                present = {k.lower() for k, _ in headers}
                for key, value in self.headers.items():
                    if key.lower().encode() not in present:
                        headers.append((key.lower().encode(), value.encode()))
                if no_store:
                    headers[:] = [(k, v) for k, v in headers if k.lower() != b"cache-control"]
                    headers.append((b"cache-control", b"no-store"))
                elif revalidate:
                    headers[:] = [(k, v) for k, v in headers if k.lower() != b"cache-control"]
                    headers.append((b"cache-control", b"no-cache"))
            await send(message)

        await self.app(scope, receive, wrapped)


SHARE_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")  # secrets.token_urlsafe(32)

PUBLIC_SECURITY_HEADERS = {
    **SECURITY_HEADERS,
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'"
    ),
    "Strict-Transport-Security": "max-age=31536000",
}


def _add_security_headers(app: FastAPI, headers: dict[str, str] | None = None) -> None:
    app.add_middleware(SecurityHeaders, headers=headers)


PING = b": ping\n\n"


def _sse(payload: dict) -> bytes:
    return b"data: " + json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n\n"


async def _pump(factory: Callable[[], AsyncIterator[str]], interval: float) -> AsyncIterator[str | None]:
    """Stücke der Quelle durchreichen; ``None`` als Lebenszeichen, wenn länger nichts kommt.

    Die Quelle läuft komplett in einer eigenen Task (SDK und anyio verlangen, dass ein
    Generator in derselben Task beendet wird, in der er gestartet wurde).
    """
    queue: asyncio.Queue = asyncio.Queue()

    async def produce() -> None:
        try:
            async with contextlib.aclosing(factory()) as source:
                async for piece in source:
                    queue.put_nowait(("piece", piece))
            queue.put_nowait(("end", None))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            queue.put_nowait(("error", exc))

    task = asyncio.create_task(produce())
    clean = False
    try:
        while True:
            try:
                kind, value = await asyncio.wait_for(queue.get(), interval)
            except TimeoutError:
                yield None
                continue
            if kind == "piece":
                yield value
            elif kind == "end":
                clean = True
                return
            else:
                clean = True  # der Erzeuger ist mit dem Fehler ohnehin fertig
                raise value
    finally:
        task.cancel()
        if clean or task.done():
            await asyncio.gather(task, return_exceptions=True)
        else:
            # Abbruch (Stopp-Knopf): Das Beenden des Claude-Programms kann einige Sekunden dauern (es wird erst höflich gebeten,
            # dann beendet). Darauf wartet die Antwort nicht, sonst hinge die Oberfläche so lange am Stopp.
            _closing.add(task)
            task.add_done_callback(_closed)


_closing: set[asyncio.Task] = set()  # abgebrochene Erzeuger, die noch aufräumen (Referenz halten, bis sie fertig sind)


def _closed(task: asyncio.Task) -> None:
    _closing.discard(task)
    if not task.cancelled() and task.exception() is not None:
        log.debug("Aufräumen nach Abbruch meldete einen Fehler: %r", task.exception())


ONLY_FILES_PROMPT = "(Die Nachricht enthält nur Anhänge, keinen weiteren Text. Gehe auf die Anhänge ein: fasse sie kurz zusammen und frage, was ich damit vorhabe.)"


def _title_source(text: str, metas: list[dict] | None) -> str:
    """Text für den Chat-Titel: die Frage, bei reinem Anhang dessen Anfang oder Name."""
    if text.strip():
        return text
    for meta in metas or []:
        if meta.get("text"):
            return meta["text"]
    return next((m.get("name", "") for m in metas or []), "")


def _title_from(text: str) -> str:
    text = quotes.split_quote(text)[1] or text  # ein vorangestelltes Zitat gehört nicht in den Titel
    lines = (ln.strip() for ln in text.splitlines())
    line = next((ln for ln in lines if ln and not ln.startswith("```")), "")
    line = re.sub(r"[`*#>_]", "", line)
    line = re.sub(r"\s+", " ", line).strip()
    return (line[:50].rstrip() + "…") if len(line) > 50 else (line or default_title())


FINISHED_KEEP_SECONDS = 1800  # fehlgeschlagene Läufe ohne Antwort bleiben so lange abrufbar (Seite war inzwischen neu geladen)


class Run:
    """Eine laufende Antwort. Sie gehört dem Server, nicht der Verbindung des Browsers.

    Der Browser hängt sich nur an (``follow``): Schließt er den Tab, lädt neu oder wechselt den Chat,
    läuft die Antwort weiter, wird gespeichert und der Chat als ungelesen markiert.
    """

    def __init__(self, key: tuple[str, str], text: str, first_exchange: bool) -> None:
        self.key = key
        self.text = text
        self.first_exchange = first_exchange
        self.events: list[dict] = []  # status, compacted, delta in Reihenfolge; Nachzügler spielen sie ab
        self.parts: list[str] = []
        self.finished = False
        self.finished_at = 0.0
        self.error: str | None = None
        self.error_resets_at: int | None = None  # Nutzungslimit erreicht: Unix-Zeit der Rücksetzung
        self.kept = False  # Teilantwort trotz Fehler gespeichert
        self.stopped = False  # die Person hat den Stopp-Knopf gedrückt (auch wenn der Lauf noch gar nicht gestartet war)
        self.title: str | None = None
        self.followers = 0
        self.started = time.monotonic()
        self.task: asyncio.Task | None = None
        self.pending: dict[int, asyncio.Future] = {}  # offene Rückfragen (Zulassen/Ablehnen), nach ID
        self.actions: dict[int, dict] = {}  # Aktionen in Home Assistant, nach ID (zuletzt bekannter Stand)
        self.approval_seq = 0
        self.question_ids: set[int] = set()  # welche offenen Rückfragen Auswahlfragen (ask_user) sind und keine Freigaben
        self.waiting = 0  # wie viele Rückfragen gerade auf die Person warten
        self.limit: asyncio.Timeout | None = None  # Zeitlimit der Antwort; steht während des Wartens still
        self._left: float | None = None
        self.tool_seq = 0
        self._tick = asyncio.Event()

    @contextlib.contextmanager
    def paused(self):
        """Solange die Antwort auf die Person wartet, läuft ihr Zeitlimit nicht ab."""
        loop = asyncio.get_running_loop()
        if not self.waiting and self.limit is not None and self.limit.when() is not None:
            self._left = self.limit.when() - loop.time()
            with contextlib.suppress(RuntimeError):  # Zeitlimit schon abgelaufen
                self.limit.reschedule(None)
        self.waiting += 1
        try:
            yield
        finally:
            self.waiting -= 1
            if not self.waiting and self.limit is not None and self._left is not None:
                with contextlib.suppress(RuntimeError):
                    self.limit.reschedule(loop.time() + max(self._left, 60.0))  # mindestens eine Minute zum Abschließen
                self._left = None

    def push(self, event: dict) -> None:
        if event["type"] == "tool" and "at" not in event:
            # Stelle im Antworttext, an der der Schritt begann (bleibt bei späteren Statuswechseln gleich): So zeigt die Oberfläche
            # Text und Schritte abwechselnd, wie sie entstanden sind („Zwischenstände“, ab 0.70.1).
            known = self.actions.get(event["id"])
            event["at"] = known["at"] if known and "at" in known else self.text_offset()
        self.events.append(event)
        if event["type"] == "delta":
            self.parts.append(event["text"])
        elif event["type"] == "tool":
            self.actions[event["id"]] = {k: event.get(k, "") for k in ("label", "kind", "status", "note")}
            self.actions[event["id"]]["at"] = event["at"]
            if event.get("file"):
                self.actions[event["id"]]["file"] = event["file"]
            if event.get("artifact"):
                self.actions[event["id"]]["artifact"] = event["artifact"]
            if event.get("link"):
                self.actions[event["id"]]["link"] = event["link"]
            if event.get("undo"):
                self.actions[event["id"]]["undo"] = event["undo"]
            if event.get("detail"):
                self.actions[event["id"]]["detail"] = str(event["detail"])[:1500]  # Einzelheiten des Schritts („Anfrage“ in der aufgeklappten Liste)
            if event.get("context"):
                self.actions[event["id"]]["context"] = event["context"]  # Notiz im Projektkontext: die Oberfläche zeigt eine Karte
            if event.get("question"):
                self.actions[event["id"]]["question"] = event["question"]  # beantwortete Rückfrage: der Block im Antworttext
            if event.get("own"):
                self.actions[event["id"]]["own"] = True  # nur eigene Notizen der KI gelesen: zählt nicht als Fremdinhalt
        self.wake()

    def text_offset(self) -> int:
        """Länge des bisherigen Antworttexts in UTF-16-Einheiten (so zählt die Oberfläche)."""
        return sum(len(part.encode("utf-16-le")) for part in self.parts) // 2

    def next_tool_id(self) -> int:
        self.tool_seq += 1
        return self.tool_seq

    def action_log(self) -> list[dict]:
        """Protokoll für die Datenbank: was lief, ohne noch offene Zustände."""
        done = {"running": "abgebrochen", "waiting": "abgebrochen"}
        return [{**a, "status": done.get(a["status"], a["status"])} for a in self.actions.values()]

    def wake(self) -> None:
        tick, self._tick = self._tick, asyncio.Event()
        tick.set()

    async def wait(self, timeout: float) -> bool:
        tick = self._tick
        try:
            await asyncio.wait_for(tick.wait(), timeout)
        except TimeoutError:
            return False
        return True

    def final_event(self) -> dict:
        if self.error:
            event = {"type": "error", "message": self.error, "kept": self.kept, "text": "" if self.kept else self.text}
            if self.error_resets_at:
                event["resets_at"] = self.error_resets_at
            return event
        if self.stopped:
            # Ohne Teilantwort ist die Frage wieder zurückgenommen: die Oberfläche legt Text und Anhänge zurück ins Eingabefeld
            return {"type": "stopped", "kept": self.kept, "text": "" if self.kept or self.text == ONLY_FILES_PROMPT else self.text, "title": self.title}
        return {"type": "done", "title": self.title}


async def follow(run: Run) -> AsyncIterator[bytes]:
    """Den Verlauf einer Antwort als Ereignisstrom ausliefern (von Anfang an, auch für Nachzügler)."""
    run.followers += 1
    seen = 0
    try:
        while True:
            batch = run.events[seen:]
            seen += len(batch)
            text: list[str] = []
            for event in batch:
                if event["type"] == "delta":
                    text.append(event["text"])  # viele kleine Stücke beim Nachholen zu einem zusammenfassen
                    continue
                if text:
                    yield _sse({"type": "delta", "text": "".join(text)})
                    text = []
                yield _sse(event)
            if text:
                yield _sse({"type": "delta", "text": "".join(text)})
            if run.finished and seen >= len(run.events):
                break
            if not batch and not await run.wait(KEEPALIVE_SECONDS):
                yield PING
        yield _sse(run.final_event())
    finally:
        run.followers -= 1


IMAGE_HEADERS = {
    # Eigene Bilder (auch SVG) dürfen nie Skripte der App-Herkunft ausführen, falls jemand die Adresse direkt öffnet.
    "Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'",
    "Cache-Control": "no-cache",
}


def register_branding_routes(app: FastAPI, branding: Branding) -> None:
    """Name, Logo, Theme und eigenes CSS; bewusst ohne Anmeldung, die Anmeldeseite braucht sie ebenfalls."""

    def image(kind: str) -> FileResponse:
        path, media = branding.asset(kind)
        return FileResponse(path, media_type=media, headers=IMAGE_HEADERS)

    @app.get("/branding/logo", include_in_schema=False)
    def logo() -> FileResponse:
        return image("logo")

    @app.get("/branding/logo-full", include_in_schema=False)
    def logo_full() -> FileResponse:
        return image("logo-full")

    @app.api_route("/branding/icon", methods=["GET", "HEAD"], include_in_schema=False)
    def icon() -> FileResponse:
        return image("icon")

    @app.api_route("/favicon.ico", methods=["GET", "HEAD"], include_in_schema=False)
    def favicon() -> FileResponse:
        return image("icon")

    @app.get("/branding/theme.css", include_in_schema=False)
    async def theme_css() -> Response:
        css = await branding.theme_css()
        etag = '"' + hashlib.sha1(css.encode()).hexdigest()[:16] + '"'
        return Response(css, media_type="text/css", headers={"ETag": etag, "Cache-Control": "no-cache"})

    @app.get("/branding/custom.css", include_in_schema=False)
    def custom_css() -> Response:
        return Response(branding.custom_css(), media_type="text/css", headers={"Cache-Control": "no-cache"})

    @app.get("/branding/lang.js", include_in_schema=False)
    def lang_js() -> Response:
        """Sprache der Oberfläche und (für Englisch) das Wörterbuch; bewusst ohne Anmeldung wie die übrigen Branding-Dateien."""
        return Response(i18n.ui_script(), media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    @app.get("/branding/manifest.webmanifest", include_in_schema=False)
    def manifest() -> Response:
        return Response(branding.manifest_json(), media_type="application/manifest+json")


def _login_page(branding: Branding, version: str, for_app: bool = False) -> HTMLResponse:
    page = i18n.translate_html((STATIC_DIR / "login.html").read_text(encoding="utf-8"))
    note = (
        '<p class="app-note" role="note">' + html.escape(tr("Du meldest dich für die App an. Prüfe, dass die Adresse oben im Browser deine eigene ist.")) + "</p>"
        if for_app else ""
    )
    page = page.replace("__APPNOTE__", note)
    return HTMLResponse(branding.render(page, version), headers={"Cache-Control": "no-store"})


def _shared_page(branding: Branding, version: str) -> HTMLResponse:
    page = i18n.translate_html((STATIC_DIR / "shared.html").read_text(encoding="utf-8"))
    return HTMLResponse(branding.render(page, version), headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow, noarchive", "Referrer-Policy": "no-referrer"})


def _index_page(branding: Branding, version: str, embed: str) -> HTMLResponse:
    page = i18n.translate_html((STATIC_DIR / "index.html").read_text(encoding="utf-8"))
    return HTMLResponse(branding.render(page, version, embed), headers={"Cache-Control": "no-store"})


class KnowledgeBody(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    data: str = Field(max_length=knowlib.MAX_BASE64_CHARS)  # Base64; Datei oder ZIP, wird nur im Arbeitsspeicher verarbeitet


KNOWLEDGE_EDIT_CHARS = 60_000  # Bearbeiten in der Oberfläche (die Anfrage ist auf 128 KB begrenzt)


class KnowledgeTextBody(BaseModel):
    content: str = Field(min_length=1, max_length=KNOWLEDGE_EDIT_CHARS)


class SkillGithubBody(BaseModel):
    url: str = Field(min_length=1, max_length=500)


class SkillUploadBody(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    data: str = Field(max_length=skilllib.MAX_BASE64_CHARS)  # Base64; SKILL.md, .skill oder ZIP


class SkillWriteBody(BaseModel):
    name: str = Field(default="", max_length=64)
    description: str = Field(min_length=1, max_length=skilllib.DESCRIPTION_MAX)
    instructions: str = Field(min_length=1, max_length=skilllib.SKILL_MD_MAX)


class SkillPatchBody(BaseModel):
    enabled: bool


class PluginServerBody(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    auth: str = Field(default="", max_length=20)


class PluginImportBody(BaseModel):
    data: str = Field(max_length=int(plugins_github.MAX_BYTES * 4 / 3) + 16)  # Base64; ZIP aus der Vorschau
    source: str = Field(min_length=1, max_length=200)
    skills: list[str] = Field(default_factory=list, max_length=pluginlib.MAX_IMPORT_SKILLS)
    servers: list[PluginServerBody] = Field(default_factory=list, max_length=pluginlib.MAX_IMPORT_SERVERS)


class MemoryBody(BaseModel):
    scope: Literal["household", "person", "project"]
    topic: str = Field(min_length=2, max_length=60)
    content: str = Field(min_length=3, max_length=CONTENT_MAX)
    project_id: str = Field(default="", max_length=64)


class MemoryUndoBody(BaseModel):
    """Eine Gedächtnis-Änderung der KI zurücknehmen: ``prev`` = Text davor (leer: gab es nicht), ``now`` = Text danach (leer: gelöscht)."""
    scope: Literal["household", "person", "project"]
    topic: str = Field(min_length=2, max_length=60)
    prev: str | None = Field(default=None, max_length=CONTENT_MAX)
    now: str | None = Field(default=None, max_length=CONTENT_MAX)
    project_id: str = Field(default="", max_length=64)


class InstructionsBody(BaseModel):
    text: str = Field(max_length=INSTRUCTIONS_MAX)


class MemoryImportBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    data: str = Field(min_length=1)


class MemoryImportEntry(BaseModel):
    topic: str = Field(max_length=300)
    content: str = Field(max_length=3000)
    replace: bool = False


class MemoryImportCommit(BaseModel):
    scope: Literal["household", "person"] = "person"
    entries: list[MemoryImportEntry] = Field(default_factory=list, max_length=memlib.MAX_ENTRIES)
    instructions: str | None = Field(default=None, max_length=INSTRUCTIONS_MAX)
    instructions_mode: Literal["replace", "append"] = "replace"


class GithubTokenBody(BaseModel):
    token: str = Field(max_length=400)


class ApproveBody(BaseModel):
    id: int
    decision: Literal["allow", "deny", "allow_chat"]


class AnswerItem(BaseModel):
    selected: list[Annotated[int, Field(ge=0, le=9)]] = Field(default_factory=list, max_length=10)
    other: str = Field(default="", max_length=2000)


class AnswerBody(BaseModel):
    """Antwort auf ``ask_user``: je Frage eine Auswahl (oder null), alles übersprungen oder direkt im Eingabefeld getippt."""
    id: int
    answers: list[AnswerItem | None] = Field(default_factory=list, max_length=4)
    skipped: bool = False
    direct: str = Field(default="", max_length=4000)


@dataclass
class Allowances:
    """Freigaben für einen Chat (nur Arbeitsspeicher, nach einem Neustart wird wieder gefragt)."""
    home: set[tuple[str, str]] = field(default_factory=set)  # Änderungen in Home Assistant: (Person, Chat)
    github: set[tuple[str, str, str]] = field(default_factory=set)  # GitHub je Repository: (Person, Chat, „besitzer/name“)
    connectors: set[tuple[str, str, int]] = field(default_factory=set)  # je Konnektor: (Person, Chat, Konnektor)
    servers: set[tuple[str, str, str]] = field(default_factory=set)  # je Linux-Server: (Person, Chat, Server-Kennung)


_ALLOWANCES: "weakref.WeakKeyDictionary[Store, Allowances]" = weakref.WeakKeyDictionary()


def allowances(store: Store) -> Allowances:
    value = _ALLOWANCES.get(store)
    if value is None:
        value = _ALLOWANCES[store] = Allowances()
    return value


def register_chat_routes(
    app: FastAPI,
    settings: Settings,
    store: Store,
    backend: ChatBackend,
    runs: dict,
    current_profile: Callable[..., Profile],
    write_guard: Callable[..., None],
    me_extra: dict,
    health: Health | None = None,
    ha: HaApi | None = None,
    channel: str = "ingress",
    scanner: OverviewScanner | None = None,
    scheduler: Scheduler | None = None,
    registry: Registry | None = None,
    public_peers: PeerLog | None = None,
    images: ImageService | None = None,
    connectors: ConnectorService | None = None,
    github_accounts: GithubAccounts | None = None,
    voice: VoiceService | None = None,
    house: HouseCheck | None = None,
) -> None:
    """Chat-API; für Ingress und Domain identisch, nur die Zuordnung der Person unterscheidet sich."""
    # „In diesem Chat immer zulassen“: gilt für Ingress und Domain zusammen (dieselbe Person, derselbe Chat, egal an welchem Gerät)
    allow = allowances(store)
    chat_allow, github_allow, connector_allow, server_allow = allow.home, allow.github, allow.connectors, allow.servers
    connectors = connectors or make_connectors(settings, store, registry or Registry.from_settings(settings, store))
    limits = limitlib.shared(store)
    welcome = newslib.Welcome(store)
    presence = notifierlib.presence_for(store)
    notifier = notifierlib.notifier_for(store, settings, ha)
    if scheduler is not None:
        scheduler.phone_services = notifier.selected  # geplante Aufgaben melden an dieselben Geräte
    model_ids = {m["id"] for m in settings.model_choices()}
    if moved := store.replace_models(settings.model_replacements()):
        log.info("Gespeicherte Modellwahlen auf den Nachfolger umgestellt: %d", moved)
    server_hub = serverlib.hub_for(store, settings, SERVER_DIR, AGENT_BIN_DIR)
    # Was die KI in Home Assistant ändert, für „Haus“ → „Änderungen“ (auch wenn die Seite aus ist)
    journal = Journal(store, ha, HA_CONFIG_DIR / "www") if ha is not None and ha.enabled else None

    def voice_gender(profile_id: str) -> str:
        """Gewählte Stimme der Person beim Sprechen (Standard weiblich)."""
        return store.profile_voice_gender(profile_id) or voicelib.DEFAULT_GENDER

    def user_default_model(profile_id: str) -> str:
        """Standardmodell der Person für neue Chats ('' = Auto); ein nicht mehr wählbares Modell zählt als Auto."""
        wanted = store.profile_default_model(profile_id)
        return wanted if wanted in model_ids else ""

    def concrete_model(selection: str) -> str:
        """Auto (oder keine Angabe) = das in der App eingestellte Modell, sonst das gewählte.

        Für die Antwort selbst wählt Auto je Nachricht (``autoroute``); hier steht das normale Modell, etwa für Titel,
        Zusammenfassungen und um zu entscheiden, ob ein Wechsel des Modells den Anbieter wechselt."""
        return settings.model if selection in ("", AUTO_MODEL) else selection

    auto_tiers = autoroute.Tiers.from_choices(settings.model, [m["id"] for m in settings.model_choices()] or [settings.model])
    auto_openai = autoroute.openai_tiers(list(settings.openai_models)) if settings.openai_active else None  # nur wenn ChatGPT eingeschaltet ist
    auto_levels = autoroute.AutoMemory()  # zuletzt von Auto gewählte Stufe je Chat (nur Arbeitsspeicher)
    accounts = github_accounts or GithubAccounts(store, Vault(VAULT_PATH))
    images = images or ImageService(settings)
    voice = voice or VoiceService(settings, ha)
    live_sessions = livelib.LiveSessions(settings.voice_openai_key, voice.transport)
    app.state.live_sessions = live_sessions
    voice_limit = RateLimiter(90, 60)  # Aufnahmen und Vorlese-Stücke je Person und Minute

    def voice_allowed(profile: Profile) -> bool:
        return settings.voice_level(profile) == "on"

    def need_voice(profile: Profile) -> None:
        if not voice_allowed(profile):
            raise HTTPException(status_code=403, detail=tr("Sprache ist für dich nicht freigeschaltet."))
        if not voice_limit.allow(profile.id):
            raise HTTPException(status_code=429, detail=tr("Gerade zu viele Anfragen, bitte kurz warten"))

    def live_available() -> bool:
        return settings.voice_live and bool(settings.voice_openai_key)

    def voice_setup(profile: Profile, specs: list, context: ContextToolbox, level: str, instructions: str, personal: str) -> voice_brain.Setup:
        """Vorgaben der Sprachsitzung: kurze Systemanweisung und wenige Werkzeuge (aus denen der Antwort gefiltert)."""
        tools = [s for s in specs if s.name in voice_brain.TOOLS]
        system = voice_brain.system_prompt(settings.app_name, i18n.language() == "en")
        system += "\n\n" + voicelib.voice_note(settings.voice_instructions)
        system += "\n\n" + context.voice_note([p.label or p.id for p in settings.profiles], level, any(s.name.startswith("ha_") for s in tools))
        if personal and personal.strip():
            system += "\n\nPersönliche Anweisungen der Person:\n" + personal.strip()
        if instructions and instructions.strip():
            system += "\n\nAnweisungen für alle Chats dieses Projekts:\n" + instructions.strip()
        return voice_brain.Setup(model=settings.voice_model, system=system, tools=tools, web=any(s.name == "web_fetch" for s in tools))

    title_lock = asyncio.Lock()  # Titel einzeln nacheinander, damit sie keine Antworten ausbremsen
    export_limit = RateLimiter(4, 600)  # ZIP-Export nicht im Sekundentakt
    scan_limit = RateLimiter(4, 600)  # „Neu einlesen“ nicht im Sekundentakt
    import_limit = RateLimiter(30, 600)  # Gedächtnis-Import: Vorschau und Übernehmen

    def ha_level(profile: Profile) -> str:
        """Stufe des Zugriffs auf Home Assistant für diese Person über diesen Zugangsweg."""
        if ha is None or not ha.enabled:
            return "none"
        if channel == "public" and not settings.ha_access_via_domain:
            return "none"
        return profile.ha_access or settings.ha_access_default

    def github_level(profile: Profile) -> str:
        """Stufe des Zugriffs auf GitHub für diese Person (none, read, write)."""
        # Jede Person darf, sobald sie ihr eigenes Konto verbunden hat; Änderungen fragen im Chat immer nach.
        return "write" if accounts.enabled_for(profile.id) else "none"

    def household_writable(profile: Profile) -> bool:
        """Darf diese Person das Haushaltsgedächtnis ändern? (Einstellung der Konfiguration, unabhängig vom Zugangsweg)"""
        if settings.memory_household_writers == "all":
            return True
        return (profile.ha_access or settings.ha_access_default) == "write"

    def overview_allowed(profile: Profile) -> bool:
        """Der Smarthome-Überblick gilt für alle Personen mit Zugriff auf Home Assistant (mindestens Lesen)."""
        return settings.memory_enabled and scanner is not None and ha_level(profile) != "none"

    def scan_status() -> dict:
        return {**scanner.status(), "auto_days": settings.ha_scan_days}

    def research_day() -> str:
        return datetime.now().strftime("%Y-%m-%d")

    def research_state(profile: Profile) -> dict:
        used = store.research_used(profile.id, research_day())
        limit = settings.research_daily_limit
        return {"limit": limit, "left": max(0, limit - used), "questions": researchlib.MAX_QUESTIONS, "minutes": researchlib.TOTAL_SECONDS // 60}

    @app.get("/api/research")
    def research_info(profile: Profile = Depends(current_profile)) -> dict:
        """Stand von Deep Research für die Warnung beim Einschalten: Tageslimit, Rest, Grenzen je Lauf."""
        if not settings.research_enabled or settings.web_level(profile) != "on":
            raise HTTPException(status_code=404, detail=tr("Nicht verfügbar"))
        return research_state(profile)

    async def is_admin(profile: Profile) -> bool:
        """Administrator der App: im Profil eingetragen (``admin``) oder Administrator in Home Assistant."""
        if profile.admin:
            return True
        ha_id = registry.ha_id_of(profile) if registry else profile.ha_user_id.lower()
        lookup = getattr(ha, "admin_ids", None)
        return bool(ha_id and lookup is not None and ha_id in await lookup())

    async def server_allowed(profile: Profile) -> bool:
        """Zugriff auf Server: ``server_access``/Standard (``Settings.server_level``), dazu jeder Administrator der App
        (Profil-Schalter oder Administrator in Home Assistant), solange das Profil nicht ausdrücklich ``off`` hat."""
        if settings.server_level(profile) == "on":
            return True
        if not settings.servers_enabled or profile.server_access:
            return False
        return await is_admin(profile)

    async def house_level(profile: Profile) -> str:
        """Zugriff auf die Seite „Haus“: ``house_access``/Standard (``Settings.house_level``), Administratoren (auch die nur
        in Home Assistant eingetragenen) verwalten, solange das Profil nichts anderes sagt. Über die Domain nur, wenn dort
        überhaupt Zugriff auf Home Assistant erlaubt ist."""
        if house is None or not settings.house_enabled or (channel == "public" and not settings.ha_access_via_domain):
            return "off"
        level = settings.house_level(profile)
        if level != "manage" and not profile.house_access and await is_admin(profile):
            return "manage"
        return level

    async def house_new(findings: list[dict]) -> None:
        """Neue Befunde im Haus: eine gebündelte Meldung aufs Handy aller, die die Seite verwalten dürfen (nicht „nur ansehen“)."""
        if not settings.house_notify:
            return
        title = tr("Haus: 1 neuer Befund") if len(findings) == 1 else tr("Haus: {n} neue Befunde", n=len(findings))
        lines = [house_headline(f) for f in findings[:3]]
        if len(findings) > 3:
            lines.append(tr("und {n} weitere", n=len(findings) - 3))
        for profile in settings.profiles:
            level = settings.house_level(profile)
            if level != "manage" and not profile.house_access and await is_admin(profile):
                level = "manage"
            if level == "manage":
                notifier.spawn_text(profile, "copilot-house", title, "\n".join(lines), view="house")

    if house is not None:
        house.on_new = house_new

    if scheduler is not None:  # geplante Aufgaben dürfen die Server ansehen (nur lesen), wenn die Person es im Chat dürfte
        scheduler.server_hub = server_hub
        scheduler.server_allowed = server_allowed

    async def server_pending(server: dict, key: dict) -> None:
        """Ein neuer Server wartet auf Bestätigung: Meldung aufs Handy der Person, die das Skript erstellt hat (bei ihr gilt der Name als
        „erstellt von“); ist sie nicht mehr zu finden oder darf keine Server verwalten, an alle, die es dürfen. Wer die Oberfläche gerade
        offen hat, braucht keine Meldung. Geht es nicht aufs Handy (kein Gerät, Home Assistant nicht erreichbar), erscheint sie in Home Assistant,
        sofern ``servers.ha_notifications`` an ist."""
        creator = [p for p in settings.profiles if (p.label or p.id) == key.get("created_by")]
        recipients = [p for p in creator if await server_allowed(p)]
        if not recipients:
            recipients = [p for p in settings.profiles if await server_allowed(p)]
        title = tr("Neuer Server wartet auf Bestätigung")
        message = tr("{name} hat sich gemeldet. Bestätige ihn in der Server-Übersicht.", name=server["name"])

        async def fallback() -> None:
            if server_hub.notify is not None:
                await server_hub.notify(title, message)
        for profile in recipients:
            notifier.spawn_text(profile, f"copilot-server-{server['id']}", title, message, fallback=fallback)

    server_hub.on_pending = server_pending

    async def autoupdate_result(server: dict, run: dict) -> None:
        """Ein Lauf der automatischen Aktualisierung ist zu Ende (oder ausgefallen): Meldung aufs Handy aller, die Server verwalten dürfen."""
        title, message = result_title(server, run)

        async def fallback() -> None:
            if server_hub.notify is not None:
                await server_hub.notify(title, message)
        for profile in settings.profiles:
            if await server_allowed(profile):
                notifier.spawn_text(profile, f"copilot-autoupdate-{server['id']}", title, message, fallback=fallback)

    server_hub.autoupdate.on_result = autoupdate_result

    async def server_profile(profile: Profile = Depends(current_profile)) -> Profile:
        if not await server_allowed(profile):
            raise HTTPException(status_code=403, detail=tr("Kein Zugriff"))
        return profile

    @app.get("/api/me")
    async def me(profile: Profile = Depends(current_profile)) -> dict:
        admin = await is_admin(profile)
        return {
            "usage_all": admin,  # darf die Verbrauchsübersicht „Alle Personen“ sehen
            "id": profile.id,
            "label": profile.label,
            "picture": bool(profile.ha_user_id) and ha is not None and ha.enabled,
            "app_name": settings.app_name,
            "default_effort": settings.default_effort,
            "test_mode": settings.backend == "echo",
            "notices": health.notices() if health else [],
            "ha_access": ha_level(profile),
            "github": github_level(profile),
            "web": settings.web_level(profile) == "on",
            "voice": voice_allowed(profile),
            "voice_wake": settings.app_name if voice_allowed(profile) else "",
            "connectors": connectors.level(profile.id) >= 1,
            "servers": await server_allowed(profile),
            **(await house_me(profile)),
            "models": settings.model_choices(),
            "default_model": settings.model,
            # Auto wählt zwischen diesen (Claude, dazu OpenAI, wenn eingeschaltet)
            "auto_models": list(dict.fromkeys(model_label(m) for t in (auto_tiers, auto_openai) if t for m in (t.light, t.normal))),
            "user_model": user_default_model(profile.id),
            "design": store.profile_design(profile.id) or DEFAULT_DESIGN,
            "voice_gender": voice_gender(profile.id),
            "ha_look": store.profile_ha_look(profile.id),
            "openai": settings.openai_active,
            "limits": limits.current(),
            "schedules": settings.schedules_enabled and scheduler is not None,
            "notify_phone": notifier.available,  # die Geräte der Person ermittelt der Melder beim Senden aus Home Assistant
            "notify": notifier.available,
            "notify_ha": ha is not None and ha.enabled,
            "memory": settings.memory_enabled,
            "incognito": settings.incognito_enabled,
            "sharing": settings.sharing,
            "sharing_public": settings.sharing == "public" and bool(settings.public_base_url),
            "research": research_state(profile) if settings.research_enabled and settings.web_level(profile) == "on" else None,
            "overview": overview_allowed(profile),
            "overview_notice": admin and overview_allowed(profile),  # Hinweis oben zum Einlesen: nur Administratoren
            "setup": channel == "ingress",
            "setup_open": setup_check.banner(settings) if channel == "ingress" else None,
            "welcome": welcome.state(profile.id),
            "app_access": settings.app_access,
            **me_extra,
        }

    @app.get("/api/devices")
    def devices_list(profile: Profile = Depends(current_profile)) -> dict:
        """Geräte der mobilen App dieser Person (nur eigene; ohne App-Zugang leer)."""
        if not settings.app_access:
            return {"devices": []}
        return {"devices": [d for d in store.device_list(profile.id) if d["status"] != "expired"]}

    @app.delete("/api/devices/{device_id}", status_code=204, dependencies=[Depends(write_guard)])
    def devices_revoke(device_id: str, profile: Profile = Depends(current_profile)) -> Response:
        if not re.fullmatch(r"[0-9a-f]{16}", device_id) or not store.device_revoke(profile.id, device_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        log.info("App-Gerät %s von der Person entfernt (Profil %s)", device_id, profile.id)
        return Response(status_code=204)

    @app.delete("/api/devices", status_code=204, dependencies=[Depends(write_guard)])
    def devices_revoke_all(profile: Profile = Depends(current_profile)) -> Response:
        count = store.device_revoke_all(profile.id)
        log.info("Alle App-Geräte entfernt (%d, Profil %s)", count, profile.id)
        return Response(status_code=204)

    @app.get("/api/me/picture")
    async def me_picture(profile: Profile = Depends(current_profile)) -> Response:
        """Das Profilbild der Person aus Home Assistant (Einstellungen der Person dort); ohne Bild 404, die Oberfläche zeigt dann den Buchstaben."""
        try:
            found = await ha.person_picture(profile.ha_user_id) if ha is not None and profile.ha_user_id else None
        except HaApiError:
            found = None
        if not found:
            raise HTTPException(status_code=404, detail="kein Profilbild")
        return Response(found[0], media_type=found[1], headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})

    def style_known(profile: Profile, style_id: str) -> bool:
        return style_id in ("", stylelib.NONE) or stylelib.is_preset(style_id) or store.style_get(profile.id, style_id) is not None

    def style_text(profile: Profile, style_id: str) -> str:
        """Anweisungstext des Stils, der in diesem Chat gilt ('' = Standard der Person, 'none' = keiner)."""
        sid = style_id or store.profile_default_style(profile.id)
        if not sid or sid == stylelib.NONE:
            return ""
        if stylelib.is_preset(sid):
            return stylelib.preset_rules(sid)
        own = store.style_get(profile.id, sid)
        return own["instructions"] if own else ""

    @app.get("/api/styles")
    def list_styles(profile: Profile = Depends(current_profile)) -> dict:
        default = store.profile_default_style(profile.id)
        if default and not style_known(profile, default):
            default = ""
        return {
            "presets": stylelib.presets(),
            "own": [{**s, "preset": False} for s in store.style_list(profile.id)],
            "default": default,
            "max": stylelib.MAX_OWN, "limits": {"name": stylelib.NAME_MAX, "description": stylelib.DESC_MAX, "instructions": stylelib.STYLE_MAX, "learn": stylelib.LEARN_MAX},
        }

    def clean_style(body: StyleBody) -> tuple[str, str, str]:
        name = " ".join(body.name.split())
        text = body.instructions.strip()
        if not name or not text:
            raise HTTPException(status_code=422, detail=tr("Name und Beschreibung des Stils dürfen nicht leer sein."))
        return name, " ".join(body.description.split()), text

    @app.post("/api/styles", status_code=201, dependencies=[Depends(write_guard)])
    def create_style(body: StyleBody, profile: Profile = Depends(current_profile)) -> dict:
        name, description, text = clean_style(body)
        if store.style_count(profile.id) >= stylelib.MAX_OWN:
            raise HTTPException(status_code=409, detail=tr("Du hast schon {n} eigene Stile. Lösche einen, bevor du einen neuen anlegst.", n=stylelib.MAX_OWN))
        return {**(store.style_save(profile.id, None, name, description, text) or {}), "preset": False}

    @app.put("/api/styles/{style_id}", dependencies=[Depends(write_guard)])
    def update_style(style_id: str, body: StyleBody, profile: Profile = Depends(current_profile)) -> dict:
        name, description, text = clean_style(body)
        saved = store.style_save(profile.id, style_id, name, description, text)
        if saved is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {**saved, "preset": False}

    @app.delete("/api/styles/{style_id}", status_code=204, dependencies=[Depends(write_guard)])
    def delete_style(style_id: str, profile: Profile = Depends(current_profile)) -> Response:
        if not store.style_delete(profile.id, style_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    @app.post("/api/styles/learn", dependencies=[Depends(write_guard)])
    async def learn_style(body: StyleLearnBody, profile: Profile = Depends(current_profile)) -> dict:
        """Schreibstil aus Beispieltexten der Person ableiten. Der Text geht einmal an das Titelmodell und wird nicht gespeichert."""
        text = body.text.strip()
        if len(text) < 200:
            raise HTTPException(status_code=422, detail=tr("Der Beispieltext ist zu kurz. Füge mindestens ein paar Absätze deiner eigenen Texte ein."))
        describe = getattr(backend, "describe_style", None)
        usagelib.bind(store, profile.id)
        found = await describe(text) if describe else None
        if not found:
            raise HTTPException(status_code=502, detail=tr("Den Stil konnte ich gerade nicht ableiten. Versuche es gleich noch einmal."))
        return {"instructions": found}

    @app.put("/api/me/style", dependencies=[Depends(write_guard)])
    def save_default_style(body: StyleDefaultBody, profile: Profile = Depends(current_profile)) -> dict:
        """Standardstil der Person für alle Chats ohne eigene Wahl ('' = keiner)."""
        if not style_known(profile, body.style):
            raise HTTPException(status_code=422, detail=tr("Unbekannter Stil"))
        return {"style": store.set_profile_default_style(profile.id, body.style)}

    @app.put("/api/me/voice", dependencies=[Depends(write_guard)])
    def save_voice_gender(body: VoiceGenderBody, profile: Profile = Depends(current_profile)) -> dict:
        """Weibliche oder männliche Stimme beim Sprechen (Einstellungen → Allgemein); gilt auf jedem Gerät."""
        need_voice(profile)
        if body.gender not in voicelib.GENDERS:
            raise HTTPException(status_code=422, detail=tr("Unbekannte Stimme"))
        store.set_profile_voice_gender(profile.id, "" if body.gender == voicelib.DEFAULT_GENDER else body.gender)
        return {"gender": body.gender}

    @app.put("/api/me/design", dependencies=[Depends(write_guard)])
    def save_design(body: DesignBody, profile: Profile = Depends(current_profile)) -> dict:
        """Hintergrund-Muster der Person (Einstellungen → Allgemein → Design); gilt auf jedem Gerät."""
        wanted = body.design.strip()
        if wanted not in DESIGNS:
            raise HTTPException(status_code=422, detail=tr("Unbekanntes Design"))
        return {"design": store.set_profile_design(profile.id, "" if wanted == DEFAULT_DESIGN else wanted) or DEFAULT_DESIGN}

    @app.put("/api/me/ha-look", dependencies=[Depends(write_guard)])
    def save_ha_look(body: HaLookBody, profile: Profile = Depends(current_profile)) -> dict:
        """Merkt sich das Home-Assistant-Theme, das die Person zuletzt gesehen hat (der eingebettete Copilot meldet es).
        Beim Zugriff ohne Home Assistant (Domain) übernimmt die Oberfläche es, wenn die Person „Wie Home Assistant“ wählt."""
        if body.mode not in ("light", "dark"):
            raise HTTPException(status_code=422, detail=tr("Unbekanntes Design"))
        clean = {k: v.strip() for k, v in body.vars.items() if k in HA_LOOK_VARS and _COLOR_VALUE.match(v.strip())}
        if "primary-background-color" not in clean:
            raise HTTPException(status_code=422, detail=tr("Unbekanntes Design"))
        look = {"mode": body.mode, "vars": clean}
        if store.profile_ha_look(profile.id) != look:
            store.set_profile_ha_look(profile.id, look)
        return {"ok": True}

    @app.put("/api/me/model", dependencies=[Depends(write_guard)])
    def save_default_model(body: DefaultModelBody, profile: Profile = Depends(current_profile)) -> dict:
        """Standardmodell der Person für neue Chats (Einstellungen); Auto = das in der App eingestellte Modell."""
        wanted = body.model.strip()
        if wanted == AUTO_MODEL:
            wanted = ""
        if wanted and wanted not in model_ids:
            raise HTTPException(status_code=422, detail=tr("Unbekanntes Modell"))
        return {"model": store.set_profile_default_model(profile.id, wanted)}

    @app.post("/api/presence", status_code=204, dependencies=[Depends(write_guard)])
    def report_presence(body: PresenceBody, profile: Profile = Depends(current_profile)) -> Response:
        """Die Oberfläche meldet, welchen Chat sie gerade zeigt (alle 20 Sekunden und bei jedem Wechsel)."""
        presence.seen(profile.id, body.client, body.chat_id)
        return Response(status_code=204)

    @app.get("/api/notify")
    async def notify_settings(profile: Profile = Depends(current_profile)) -> dict:
        """Meldungen aufs Handy: an/aus und die Geräte, auf denen die Home-Assistant-App der Person angemeldet ist."""
        if not notifier.available:
            raise HTTPException(status_code=404, detail=tr("Home Assistant ist nicht verbunden."))
        return await notifier.devices(profile)

    @app.put("/api/notify", dependencies=[Depends(write_guard)])
    async def save_notify(body: NotifyBody, profile: Profile = Depends(current_profile)) -> dict:
        if not notifier.available:
            raise HTTPException(status_code=404, detail=tr("Home Assistant ist nicht verbunden."))
        known = {d["service"] for d in (await notifier.devices(profile))["devices"]}
        unknown = [d for d in body.devices if d not in known]
        if unknown:
            raise HTTPException(status_code=422, detail=tr("Unbekanntes Gerät: {device}", device=unknown[0]))
        notifier.save(profile, body.enabled, body.devices)
        return await notifier.devices(profile)

    @app.post("/api/welcome/seen", status_code=204, dependencies=[Depends(write_guard)])
    def welcome_seen(body: SeenBody, profile: Profile = Depends(current_profile)) -> Response:
        """Die Person hat die Einführung oder die Neuerungen mit „Okay“ bestätigt; beides erscheint nicht wieder."""
        welcome.confirm(profile.id, body.what)
        return Response(status_code=204)

    @app.get("/api/news")
    def news_history(profile: Profile = Depends(current_profile)) -> list[dict]:
        """Alle Neuerungen nach Version (Menüpunkt „Das ist neu“)."""
        return newslib.history()

    @app.get("/api/setup")
    async def setup(profile: Profile = Depends(current_profile)) -> dict:
        """Einrichtungsprüfung (nur über Home Assistant; die Konfiguration ändert man dort)."""
        if channel != "ingress":
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        items = setup_check.static_items(
            settings, profile,
            ha_enabled=ha is not None and ha.enabled,
            github_enabled=accounts.enabled_for(profile.id),
            ha_level=ha_level(profile),
            github_level=github_level(profile),
            db_problem=health.db_problem if health else None,
            pending_users=registry.pending() if registry else (),
            hostname=socket.gethostname(),
            public_peers=public_peers.recent() if public_peers else (),
        )
        gh_api = accounts.api_for(profile.id)
        await setup_check.run_live(items, ha if ha is not None and ha.enabled else None, gh_api if gh_api.enabled else None, profile, settings, notifier)
        return {"items": items, "open": setup_check.open_count(items)}

    # ------------------------------------------------------------ GitHub-Konto der Person

    github_start_limit = RateLimiter(8, 600)  # neuer Anmeldecode bei GitHub
    github_token_limit = RateLimiter(10, 600)  # eingefügte Token werden bei GitHub geprüft
    github_poll_limit = RateLimiter(400, 600)  # Browser fragt etwa alle 5 Sekunden nach; GitHub selbst wird davon getrennt gedrosselt

    def github_limit(limiter: RateLimiter, profile: Profile) -> None:
        if not limiter.allow(profile.id):
            raise HTTPException(status_code=429, detail=tr("Zu viele Versuche. Bitte in ein paar Minuten noch einmal."))

    @app.get("/api/github/account")
    async def github_account(profile: Profile = Depends(current_profile)) -> dict:
        """Stand des GitHub-Zugangs dieser Person (das Token selbst verlässt das Add-on nie); ``expired``: GitHub lehnt das Token ab."""
        await accounts.check(profile.id)
        return {
            **accounts.info(profile.id),
            "level": "write",
        }

    @app.post("/api/github/device", dependencies=[Depends(write_guard)])
    async def github_device_start(profile: Profile = Depends(current_profile)) -> dict:
        """Anmeldung bei GitHub beginnen: liefert den Code, den die Person bei GitHub eingibt."""
        github_limit(github_start_limit, profile)
        try:
            return await accounts.device_start(profile.id)
        except AccountError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from None

    @app.post("/api/github/device/poll", dependencies=[Depends(write_guard)])
    async def github_device_poll(profile: Profile = Depends(current_profile)) -> dict:
        """Stand der Anmeldung; bewusst POST: über die Domain prüft der Schutz die Herkunft, und die sendet der Browser nur bei POST."""
        github_limit(github_poll_limit, profile)
        try:
            return await accounts.device_poll(profile.id)
        except AccountError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from None

    @app.delete("/api/github/device", status_code=204, dependencies=[Depends(write_guard)])
    def github_device_cancel(profile: Profile = Depends(current_profile)) -> Response:
        accounts.device_cancel(profile.id)
        return Response(status_code=204)

    @app.post("/api/github/token", dependencies=[Depends(write_guard)])
    async def github_token(body: GithubTokenBody, profile: Profile = Depends(current_profile)) -> dict:
        """Ein selbst erzeugtes Token einfügen (wird vor dem Speichern bei GitHub geprüft)."""
        github_limit(github_token_limit, profile)
        try:
            login = await accounts.connect_token(profile.id, body.token)
        except AccountError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from None
        return {"login": login}

    @app.delete("/api/github/account", status_code=204, dependencies=[Depends(write_guard)])
    def github_disconnect(profile: Profile = Depends(current_profile)) -> Response:
        accounts.disconnect(profile.id)
        github_allow.difference_update({k for k in github_allow if k[0] == profile.id})  # „in diesem Chat immer zulassen“ gilt nicht für ein anderes Konto
        return Response(status_code=204)

    # ------------------------------------------------------------ Konnektoren

    connector_limit = RateLimiter(40, 600)  # Verbinden, Anmelden und Neu-Einlesen sprechen mit fremden Servern: nicht im Sekundentakt
    callback_limit = RateLimiter(30, 600)

    def connector_guard(profile: Profile) -> None:
        if connectors.level(profile.id) < 1:
            raise HTTPException(status_code=403, detail=tr("Kein Zugriff"))

    def connector_call_limit(profile: Profile) -> None:
        if not connector_limit.allow(profile.id):
            raise HTTPException(status_code=429, detail=tr("Zu viele Versuche. Bitte in ein paar Minuten noch einmal."))

    def connector_fail(exc: ConnectorError) -> HTTPException:
        return HTTPException(status_code=exc.status, detail=str(exc))

    def connector_overview(profile: Profile) -> dict:
        redirect, manual = connectors.redirect_uri()
        return {
            "items": connectors.listing(profile.id),
            "can_create": connectors.can_create(profile.id),
            "redirect_uri": redirect,
            "manual_redirect": manual,
            "write_confirm": settings.connector_write_confirm,
            "allow_private": settings.connector_allow_private,
        }

    register_server_routes(app, settings, server_hub, server_profile, write_guard)
    async def house_advise(profile: Profile, system: str, prompt: str) -> str:
        """Eine Einschätzung des Update-Beraters: mit dem Modell der Person, auf ihr Kontingent, ohne Werkzeuge."""
        advise = getattr(backend, "advise", None)
        if advise is None:
            raise BackendError(tr("Die KI ist gerade nicht verfügbar."))
        model = concrete_model(user_default_model(profile.id))
        if provider_of(model) != "openai" and any(i["status"] == "rejected" for i in limits.current()):
            raise BackendError(tr("Das Nutzungslimit deines Abos ist erreicht."))
        usagelib.bind(store, profile.id)
        async with asyncio.timeout(ADVICE_TIMEOUT):
            return await advise(system, prompt, model=model)

    advisor = UpdateAdvisor(store, ha, settings.language) if house is not None and ha is not None else None
    house_me = register_house_routes(
        app, settings, house, current_profile, write_guard, house_level, ha_level, journal, advisor, house_advise,
    )

    @app.get("/api/connectors")
    def connectors_list(profile: Profile = Depends(current_profile)) -> dict:
        connector_guard(profile)
        return connector_overview(profile)

    @app.get("/api/connectors/catalog")
    def connectors_catalog(profile: Profile = Depends(current_profile)) -> dict:
        connector_guard(profile)
        return {
            "checked": connector_catalog.checked(),
            "categories": connector_catalog.categories(),
            "connectors": connector_catalog.entries(),
            "guides": connector_catalog.guides(),
        }

    @app.get("/api/connectors/registry")
    async def connectors_registry(q: str = "", cursor: str = "", profile: Profile = Depends(current_profile)) -> dict:
        connector_guard(profile)
        connector_call_limit(profile)
        try:
            return await connectors.registry_search(profile.id, q, cursor)
        except ConnectorError as exc:
            raise connector_fail(exc) from None

    @app.get("/api/connectors/{connector_id}/icon")
    def connectors_icon(connector_id: int, profile: Profile = Depends(current_profile)) -> Response:
        connector_guard(profile)
        try:
            icon = connectors.icon(profile.id, connector_id)
        except ConnectorError as exc:
            raise connector_fail(exc) from None
        if icon is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(
            content=icon["data"], media_type=icon["mime"],
            headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox", "Cache-Control": "private, max-age=86400"},
        )

    @app.post("/api/connectors", status_code=201, dependencies=[Depends(write_guard)])
    async def connectors_create(body: ConnectorBody, profile: Profile = Depends(current_profile)) -> dict:
        connector_guard(profile)
        try:
            return await connectors.create(profile.id, body.model_dump(exclude_unset=True, exclude_none=True))
        except ConnectorError as exc:
            raise connector_fail(exc) from None

    @app.patch("/api/connectors/{connector_id}", dependencies=[Depends(write_guard)])
    async def connectors_update(connector_id: int, body: ConnectorBody, profile: Profile = Depends(current_profile)) -> dict:
        connector_guard(profile)
        try:
            return await connectors.update(profile.id, connector_id, body.model_dump(exclude_unset=True, exclude_none=True))
        except ConnectorError as exc:
            raise connector_fail(exc) from None

    @app.delete("/api/connectors/{connector_id}", status_code=204, dependencies=[Depends(write_guard)])
    def connectors_delete(connector_id: int, profile: Profile = Depends(current_profile)) -> Response:
        connector_guard(profile)
        try:
            connectors.delete(profile.id, connector_id)
        except ConnectorError as exc:
            raise connector_fail(exc) from None
        return Response(status_code=204)

    @app.post("/api/connectors/{connector_id}/connect", dependencies=[Depends(write_guard)])
    async def connectors_connect(connector_id: int, body: ConnectSecretBody, profile: Profile = Depends(current_profile)) -> dict:
        connector_guard(profile)
        connector_call_limit(profile)
        try:
            return await connectors.connect(profile.id, connector_id, body.secret)
        except ConnectorError as exc:
            raise connector_fail(exc) from None

    @app.post("/api/connectors/{connector_id}/refresh", dependencies=[Depends(write_guard)])
    async def connectors_refresh(connector_id: int, profile: Profile = Depends(current_profile)) -> dict:
        connector_guard(profile)
        connector_call_limit(profile)
        try:
            return await connectors.refresh_tools(profile.id, connector_id)
        except ConnectorError as exc:
            raise connector_fail(exc) from None

    @app.post("/api/connectors/{connector_id}/disconnect", status_code=204, dependencies=[Depends(write_guard)])
    def connectors_disconnect(connector_id: int, profile: Profile = Depends(current_profile)) -> Response:
        connector_guard(profile)
        try:
            connectors.disconnect(profile.id, connector_id)
        except ConnectorError as exc:
            raise connector_fail(exc) from None
        return Response(status_code=204)

    @app.patch("/api/connectors/{connector_id}/account", dependencies=[Depends(write_guard)])
    def connectors_account(connector_id: int, body: AccountBody, profile: Profile = Depends(current_profile)) -> dict:
        connector_guard(profile)
        try:
            return connectors.set_account(profile.id, connector_id, enabled=body.enabled, tools=body.tools)
        except ConnectorError as exc:
            raise connector_fail(exc) from None

    @app.post("/api/connectors/{connector_id}/oauth/start", dependencies=[Depends(write_guard)])
    async def connectors_oauth_start(connector_id: int, profile: Profile = Depends(current_profile)) -> dict:
        connector_guard(profile)
        connector_call_limit(profile)
        try:
            return await connectors.begin_oauth(profile.id, connector_id)
        except ConnectorError as exc:
            raise connector_fail(exc) from None

    @app.post("/api/connectors/oauth/finish", dependencies=[Depends(write_guard)])
    async def connectors_oauth_finish(body: OauthFinishBody, profile: Profile = Depends(current_profile)) -> dict:
        """Ohne Domain-Zugang: die Person fügt die Adresse ein, zu der der Browser nach der Anmeldung weitergeleitet hat."""
        connector_guard(profile)
        connector_call_limit(profile)
        code, state, error = connectors.parse_redirect(body.redirect_url)
        if error and not code:
            raise HTTPException(status_code=400, detail=tr("Der Dienst hat die Anmeldung abgelehnt") + f": {error[:200]}")
        try:
            done = await connectors.finish_oauth(state, code, profile_id=profile.id)
        except ConnectorError as exc:
            raise connector_fail(exc) from None
        return next((v for v in connectors.listing(profile.id) if v["id"] == done["connector"]), {})

    @app.get("/connectors/callback", response_class=HTMLResponse)
    async def connectors_callback(request: Request) -> HTMLResponse:
        """Rückkehr des Browsers nach der Anmeldung beim Dienst (nur mit Domain-Zugang). Keine Sitzung nötig: ``state`` bindet an Person und Konnektor."""
        peer = request.client.host if request.client else ""
        if not callback_limit.allow(peer or "?"):
            return _connector_page(False, tr("Zu viele Versuche. Bitte in ein paar Minuten noch einmal."))
        code = request.query_params.get("code", "")
        state = request.query_params.get("state", "")
        error = request.query_params.get("error_description") or request.query_params.get("error") or ""
        if error and not code:
            connectors.drop_flow(state)
            return _connector_page(False, tr("Der Dienst hat die Anmeldung abgelehnt") + f": {error[:200]}")
        try:
            await connectors.finish_oauth(state, code)
        except ConnectorError as exc:
            # Feste Texte statt der Fehlermeldung selbst: die Seite ist ohne Anmeldung erreichbar und soll keine Einzelheiten preisgeben.
            if exc.status == 502:
                return _connector_page(False, tr("Der Dienst hat die Anmeldung nicht angenommen. Öffne im HA Copilot die Konnektoren und melde dich noch einmal an."))
            return _connector_page(False, tr("Die Anmeldung ist abgelaufen oder gehört nicht zu dieser Sitzung. Bitte noch einmal anmelden."))
        return _connector_page(True, tr("Der Konnektor ist verbunden. Du kannst dieses Fenster schließen und zum HA Copilot zurückkehren."))

    # ------------------------------------------------------------------ Sprache

    @app.get("/api/voice")
    async def voice_status(profile: Profile = Depends(current_profile)) -> dict:
        """Stand der Sprachfunktion für diese Person: freigeschaltet, womit erkannt und womit gesprochen wird."""
        allowed = voice_allowed(profile)
        return {
            "allowed": allowed,
            "stt": await voice.provider() if allowed else "",
            "speech": await voice.speech() if allowed else "device",
            "gender": voice_gender(profile.id),
            "genders": await voice.genders() if allowed else [],  # Stimmen, die Home Assistant liefern kann
            "name": settings.app_name,
            "language": settings.language,
            "browser": settings.voice_browser_stt,
            "live": allowed and live_available(),
            "chat_days": settings.voice_chat_days,
        }

    @app.post("/api/voice/transcribe", dependencies=[Depends(write_guard)])
    async def voice_transcribe(request: Request, profile: Profile = Depends(current_profile)) -> dict:
        """Aufnahme (WAV, 16 Bit, mono) in Text wandeln. Der Ton wird nur im Arbeitsspeicher verarbeitet und nicht gespeichert."""
        need_voice(profile)
        audio = await request.body()
        if not audio or len(audio) > voicelib.MAX_AUDIO_BYTES:
            raise HTTPException(status_code=422, detail=tr("Die Aufnahme konnte nicht gelesen werden."))
        started = time.monotonic()
        try:
            text = await voice.transcribe(audio)
        except VoiceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        log.info("Sprache: Erkennung über %s dauerte %.2f s (%.1f KB Aufnahme)", await voice.provider(), time.monotonic() - started, len(audio) / 1024)
        return {"text": text, "command": voicelib.strip_wake(text, settings.app_name)}

    @app.post("/api/voice/prepare", dependencies=[Depends(write_guard)])
    async def voice_prepare(body: VoicePrepareBody, profile: Profile = Depends(current_profile)) -> dict:
        """Beim Öffnen des Sprachfensters: die Sitzung schon starten. An Claude wird dabei noch nichts gesendet."""
        need_voice(profile)
        prepare = getattr(backend, "prepare_voice", None)
        if prepare is None:
            return {"ready": False}
        chat_id = body.chat_id or ""
        chat = store.get_chat(profile.id, chat_id) if chat_id else {}
        if chat is None:
            raise HTTPException(status_code=404, detail=tr("Dieser Chat existiert nicht mehr."))
        incognito = chat.get("kind") == "incognito"
        level = ha_level(profile)
        if level == "write":
            level = "execute"

        async def deny(label: str, details: str, offer_chat: bool) -> str:
            return "deny"

        # Nur für die Beschreibung der Werkzeuge: Anzeige und Rechte bindet jede gesprochene Nachricht selbst
        quiet: dict = {"record": lambda event: None, "next_id": lambda: 0}
        specs = []
        if level in ("read", "execute") and ha is not None:
            specs += HaToolbox(
                ha, level, limit_to_exposed=settings.ha_limit_to_exposed, confirm_writes=True, force_confirm=False,
                ask=deny, chat_allowed=lambda: False, allow_chat=lambda: None, **quiet,
            ).specs()
        context = ContextToolbox(
            store, profile.id, profile.label,
            project_id=store.chat_project_id(profile.id, chat_id) if chat_id else None, chat_id=chat_id,
            memory_enabled=settings.memory_enabled and not incognito, household_write=household_writable(profile),
            force_confirm=False, ask=deny, skills_write=not incognito, **quiet,
        )
        specs += context.specs()
        if settings.web_level(profile) == "on" and body.web is not False:
            specs += WebToolbox(**quiet).specs()
        setup = voice_setup(
            profile, specs, context, level,
            store.chat_instructions(profile.id, chat_id) if chat_id else "", store.profile_instructions(profile.id),
        )
        await prepare(profile.id, setup, chat_id)
        return {"ready": True}

    @app.post("/api/voice/live", dependencies=[Depends(write_guard)])
    async def voice_live(body: VoiceLiveBody, profile: Profile = Depends(current_profile)) -> dict:
        """Live-Gespräch beginnen: das Verbindungsangebot des Browsers an OpenAI weitergeben. Der Schlüssel bleibt hier."""
        need_voice(profile)
        if not live_available():
            raise HTTPException(status_code=403, detail=tr("Das Live-Gespräch ist nicht eingeschaltet."))
        config = livelib.session_config(settings.app_name, profile.label, settings.language,
                                        voice_gender(profile.id), settings.voice_instructions)
        try:
            session_id, answer = await livelib.create_session(settings.voice_openai_key, config, body.sdp, voice.transport)
        except VoiceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        log.info("Sprache: Live-Gespräch begonnen (%s, Stimme %s)", session_id, config["audio"]["output"]["voice"])
        live_sessions.add(session_id, profile.id)
        return {"sdp": answer, "idle": livelib.CLOSE_SECONDS, "max": livelib.MAX_SECONDS,
                "session": session_id, "alive": livelib.ALIVE_SECONDS}

    @app.post("/api/voice/live/alive", dependencies=[Depends(write_guard)])
    async def voice_live_alive(body: VoiceLiveSessionBody, profile: Profile = Depends(current_profile)) -> dict:
        return {"open": live_sessions.alive(body.session, profile.id)}

    @app.post("/api/voice/live/end", dependencies=[Depends(write_guard)])
    async def voice_live_end(body: VoiceLiveEndBody, profile: Profile = Depends(current_profile)) -> dict:
        """Ende eines Live-Gesprächs. Ohne Bestätigung von OpenAI legt das Add-on selbst auf."""
        reason = {"quiet": "Ruhe", "limit": "längste Dauer", "closed": "Sprachfenster geschlossen", "hidden": "Seite verlassen",
                  "connection": "Verbindung abgebrochen", "remote": "von OpenAI beendet", "aborted": "Aufbau abgebrochen"}[body.reason]
        await live_sessions.end(body.session, profile.id, reason, body.confirmed, body.seconds)
        return {"ok": True}

    @app.post("/api/voice/speak", dependencies=[Depends(write_guard)])
    async def voice_speak(body: VoiceTextBody, profile: Profile = Depends(current_profile)) -> Response:
        """Ein Stück Antwort vorlesen lassen (nur wenn die Stimme nicht vom Gerät kommt)."""
        need_voice(profile)
        started = time.monotonic()
        try:
            audio, mime = await voice.speak(body.text, voice_gender(profile.id))
        except VoiceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        log.info("Sprache: Stimme (%s) für %d Zeichen dauerte %.2f s", await voice.speech(), len(body.text), time.monotonic() - started)
        return Response(audio, media_type=mime, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @app.post("/api/voice/timing", dependencies=[Depends(write_guard)])
    async def voice_timing(body: VoiceTimingBody, profile: Profile = Depends(current_profile)) -> dict:
        """Die Oberfläche meldet die Zeiten einer Sprachrunde; sie landen als eine Zeile im Protokoll (keine Inhalte, nur Zahlen)."""
        need_voice(profile)
        part = lambda label, ms: f"{label} {ms / 1000:.1f} s" if ms is not None else ""  # noqa: E731
        parts = [part("Erkennung", body.stt_ms), part("Antwort" if body.path == "quick" else "KI bis erster Text", body.answer_ms),
                 part("bis erster Ton", body.first_sound_ms), part("Antwort gesamt", body.total_ms)]
        log.info("Sprache: Runde über %s: %s%s", "Schnellpfad" if body.path == "quick" else "KI", ", ".join(x for x in parts if x),
                 f", {body.sentences} Sätze" if body.sentences else "")
        return {"ok": True}

    @app.get("/api/voice/chats")
    def voice_chats(profile: Profile = Depends(current_profile)) -> list[dict]:
        """Sprachgespräche außerhalb eines Chats (stehen nicht in der Chatliste)."""
        return store.list_chats(profile.id, "voice")

    @app.post("/api/chats/{chat_id}/voice", dependencies=[Depends(write_guard)])
    async def voice_command(chat_id: str, body: VoiceTextBody, profile: Profile = Depends(current_profile)) -> dict:
        """Schneller Pfad: den Satz von Home Assistant selbst ausführen lassen, ohne KI.

        ``handled: false`` heißt: nicht verstanden oder nicht erlaubt, die Oberfläche schickt den Satz dann als
        gesprochene Nachricht an die KI. Ausgeführte Befehle stehen als Frage und kurze Antwort im Chat.
        """
        need_voice(profile)
        chat = store.get_chat(profile.id, chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        text = " ".join(body.text.split())
        previous = live_run((profile.id, chat_id))
        if previous and not previous.finished:
            raise HTTPException(status_code=409, detail=tr("In diesem Chat läuft bereits eine Antwort"))
        started = time.monotonic()
        result = await voice.quick_command(text, ha_level(profile))
        log.info("Sprache: Schnellpfad dauerte %.2f s (%s)", time.monotonic() - started, "ausgeführt" if result else "an die KI übergeben")
        if result is None:
            return {"handled": False}
        first = chat.get("title") in DEFAULT_TITLES | {tr("Sprachgespräch")} and not store.list_messages(profile.id, chat_id)
        if store.add_message(profile.id, chat_id, "user", text) is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        label = tr("Sprachbefehl über Home Assistant")
        status = "error" if result.blocked else "ok"
        store.add_message(profile.id, chat_id, "assistant", result.speech, tools=[{"label": label, "kind": "execute", "status": status, "note": ""}])
        store.set_chat_unread(profile.id, chat_id, False)  # wurde gerade gehört
        if first:
            store.rename_chat(profile.id, chat_id, _title_from(text))
        return {"handled": True, "speech": result.speech, "blocked": result.blocked}

    @app.get("/api/limits")
    def usage_limits(profile: Profile = Depends(current_profile)) -> list[dict]:
        """Warnungen zum Nutzungslimit des Abos (leer, solange alles in Ordnung ist)."""
        return limits.current()

    def is_subscription() -> bool:
        """Zugang über das Claude-Abo (nicht über einen API-Schlüssel, der Vorrang hat und nach Verbrauch abgerechnet wird)."""
        flag = getattr(backend, "subscription", None)
        if flag is not None:
            return bool(flag)
        return settings.backend == "claude" and bool(settings.claude_oauth_token) and not settings.anthropic_api_key

    probe = {"at": 0.0, "lock": asyncio.Lock()}

    @app.post("/api/usage/refresh", dependencies=[Depends(write_guard)])
    async def usage_refresh(profile: Profile = Depends(current_profile)) -> dict:
        """„Jetzt prüfen“: eine winzige Anfrage, damit Claude den aktuellen Stand der Abo-Fenster meldet (nur mit Abo, höchstens einmal pro Minute für alle)."""
        probe_limits = getattr(backend, "probe_limits", None)
        if not is_subscription() or probe_limits is None:
            raise HTTPException(status_code=409, detail=tr("Das Nutzungslimit gibt es nur mit einem Claude-Abo."))
        async with probe["lock"]:
            wait = int(PROBE_COOLDOWN - (time.monotonic() - probe["at"]))
            if probe["at"] and wait > 0:
                return {"checked": False, "retry_in": wait, "windows": limits.overview()}
            usagelib.bind(store, profile.id)
            try:
                got = await probe_limits(limits.update)
            except BackendError as exc:
                raise HTTPException(status_code=502, detail=exc.user_message) from exc
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("Limit-Prüfung fehlgeschlagen", exc_info=True)
                raise HTTPException(status_code=502, detail=tr("Die Verbindung zu Claude ist fehlgeschlagen.")) from exc
            probe["at"] = time.monotonic()
        return {"checked": True, "reported": got, "retry_in": PROBE_COOLDOWN, "windows": limits.overview(), "limits": limits.current()}

    @app.get("/api/usage")
    def usage(profile: Profile = Depends(current_profile)) -> dict:
        """Seite „Nutzung“: Stand des Abo-Limits sowie ChatGPT-Token und Bilder des Monats, jeweils für alle Personen zusammen (für jede Person gleich)."""
        generate = bool(settings.images_enabled and settings.files_enabled and images.providers())
        month = datetime.now().strftime("%Y-%m")
        euro = i18n.language() == "de"
        start, end = usagelib.period("month")
        image_cost = store.usage_cost_total("image", int(start.timestamp()), int(end.timestamp()), start.strftime("%Y-%m-%d"), (end - timedelta(seconds=1)).strftime("%Y-%m-%d")) if generate else 0.0
        return {
            "limits": limits.current(),
            "windows": limits.overview(),
            "subscription": is_subscription(),
            # Bilder und ChatGPT zählen für alle Personen zusammen (ein API-Konto, ein Limit): jede Person sieht dieselben Zahlen
            "images": {
                "enabled": generate, "month": month, "used": store.image_usage_total(month) if generate else 0, "limit": settings.image_limit_month,
                "cost": round(image_cost * (settings.usd_eur_rate if euro else 1.0), 2), "currency": "EUR" if euro else "USD",  # geschätzt, nach Listenpreisen
            },
            "openai": {
                "enabled": settings.openai_active, "month": month,
                "used": store.token_usage_total(month, "openai") if settings.openai_active else 0,
                "limit": settings.openai_limit_month * 1000,
            },
            "server_time": int(time.time()),
        }

    @app.get("/api/usage/all")
    async def usage_all(range: str = "month", profile: Profile = Depends(current_profile)) -> dict:
        """Verbrauch aller Personen (nur Administratoren): Zahlen je Person und Zeitraum, nie Inhalte."""
        if not await is_admin(profile):
            raise HTTPException(status_code=403, detail=tr("Kein Zugriff"))
        euro = i18n.language() == "de"

        def label_of(pid: str) -> str:
            remembered = store.recall_ha_profile(pid)
            return remembered[0] if remembered else ""

        labels = {p.id: p.label for p in (registry.all() if registry else settings.profiles)}
        live: dict[str, dict] = {}  # wer gerade eine Antwort erzeugen lässt (nur Anzahl und ob sie auf Zulassen wartet, nie der Chat)
        for (owner, _chat), run in list(runs.items()):
            if not run.finished:
                entry = live.setdefault(owner, {"active": 0, "waiting": 0})
                entry["active"] += 1
                entry["waiting"] += 1 if run.pending else 0
        data = usagelib.overview(
            store, labels, range, settings.usd_eur_rate if euro else 1.0, resolve=label_of, claude_billed=not is_subscription(), live=live,
        )
        return {**data, "currency": "EUR" if euro else "USD", "ranges": list(usagelib.RANGES), "subscription": is_subscription()}

    @app.get("/api/chats")
    def list_chats(profile: Profile = Depends(current_profile)) -> list[dict]:
        # "running": Antwort wird gerade erzeugt (auch wenn der Browser nicht mehr zuhört); "shared": Freigaben des Chats (instance, public)
        shares = store.share_modes(profile.id) if settings.sharing != "off" else {}
        return [
            {
                **chat,
                "shared": shares.get(chat["id"], []),
                "running": bool((run := runs.get((profile.id, chat["id"]))) and not run.finished),
                "needs_approval": bool(run and not run.finished and run.pending),
            }
            for chat in store.list_chats(profile.id)
        ]

    @app.post("/api/chats", status_code=201, dependencies=[Depends(write_guard)])
    def create_chat(
        body: CreateChatBody | None = None, profile: Profile = Depends(current_profile)
    ) -> dict:
        title = (body.title if body else None) or default_title()
        project_id = body.project_id if body else None
        kind = ""
        if body and body.voice:
            if not voice_allowed(profile):
                raise HTTPException(status_code=403, detail=tr("Sprache ist für dich nicht freigeschaltet."))
            kind, project_id, title = "voice", None, tr("Sprachgespräch")
        if body and body.incognito:
            if not settings.incognito_enabled:
                raise HTTPException(status_code=403, detail=tr("Inkognito-Chats sind ausgeschaltet."))
            if kind or project_id:
                raise HTTPException(status_code=422, detail=tr("Ein Inkognito-Chat gehört in kein Projekt."))
            kind, title = "incognito", tr("Inkognito-Chat")
        chat = store.create_chat(profile.id, title, project_id, kind=kind)
        if chat is None:
            raise HTTPException(status_code=404, detail=tr("Projekt nicht gefunden"))
        return chat

    @app.get("/api/projects")
    def list_projects(profile: Profile = Depends(current_profile)) -> list[dict]:
        return store.list_projects(profile.id)

    @app.post("/api/projects", status_code=201, dependencies=[Depends(write_guard)])
    def create_project(body: ProjectBody, profile: Profile = Depends(current_profile)) -> dict:
        name = " ".join(body.name.split())
        if not name:
            raise HTTPException(status_code=422, detail=tr("Name fehlt"))
        project = store.create_project(profile.id, name)
        if body.description.strip():
            store.set_project_description(profile.id, project["id"], body.description)
            project = store.get_project(profile.id, project["id"]) or project
        return project

    @app.patch("/api/projects/{project_id}", dependencies=[Depends(write_guard)])
    def update_project(
        project_id: str, body: PatchProjectBody, profile: Profile = Depends(current_profile)
    ) -> dict:
        if store.get_project(profile.id, project_id) is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        if body.name is not None:
            name = " ".join(body.name.split())
            if not name:
                raise HTTPException(status_code=422, detail=tr("Name fehlt"))
            store.rename_project(profile.id, project_id, name)
        if body.pinned is not None:
            store.set_project_pinned(profile.id, project_id, body.pinned)
        if body.instructions is not None:
            store.set_project_instructions(profile.id, project_id, body.instructions.strip())
        if body.description is not None:
            store.set_project_description(profile.id, project_id, body.description)
        return store.get_project(profile.id, project_id) or {}

    @app.delete("/api/projects/{project_id}", status_code=204, dependencies=[Depends(write_guard)])
    def delete_project(project_id: str, profile: Profile = Depends(current_profile)) -> Response:
        if not store.delete_project(profile.id, project_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    @app.get("/preview-frame", response_class=HTMLResponse)
    def preview_frame(profile: Profile = Depends(current_profile)) -> HTMLResponse:
        # Feste Seite ohne fremden Text; das HTML aus der Antwort kommt erst im Browser per postMessage (siehe previews.py).
        return HTMLResponse(PREVIEW_PAGE, headers=PREVIEW_HEADERS)

    @app.get("/mermaid-frame", response_class=HTMLResponse)
    def mermaid_frame(profile: Profile = Depends(current_profile)) -> HTMLResponse:
        # Feste Seite mit der mitgelieferten Mermaid-Bibliothek; der Diagrammtext kommt erst im Browser per postMessage (siehe mermaid_frame.py).
        return HTMLResponse(mermaid_page(), headers=MERMAID_HEADERS)

    @app.get("/api/chats/{chat_id}/artifacts")
    def chat_artifacts(chat_id: str, profile: Profile = Depends(current_profile)) -> list[dict]:
        if store.get_chat(profile.id, chat_id) is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return store.artifact_list(profile.id, chat_id)

    @app.get("/api/artifacts/{artifact_id}")
    def get_artifact(artifact_id: str, version: int | None = None, profile: Profile = Depends(current_profile)) -> dict:
        found = store.artifact_get(profile.id, artifact_id, version)
        if found is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return found

    @app.get("/api/artifacts/{artifact_id}/download")
    def download_artifact(artifact_id: str, version: int | None = None, profile: Profile = Depends(current_profile)) -> Response:
        found = store.artifact_get(profile.id, artifact_id, version)
        if found is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        name = artifactlib.filename(found["title"], found["kind"], found["language"])
        return Response(
            found["content"].encode("utf-8"), media_type=artifactlib.MIME[found["kind"]] + "; charset=utf-8",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
                "Content-Security-Policy": "sandbox; default-src 'none'", "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
            },
        )

    @app.put("/api/artifacts/{artifact_id}", dependencies=[Depends(write_guard)])
    def edit_artifact(artifact_id: str, body: ArtifactBody, profile: Profile = Depends(current_profile)) -> dict:
        """Die Person ändert ein Artefakt selbst oder stellt eine frühere Version wieder her; beides legt eine neue Version an."""
        found = store.artifact_get(profile.id, artifact_id)
        if found is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        title = re.sub(r"\s+", " ", body.title or "").strip() or None
        if title and re.search(r"[\x00-\x1f<>]", title):
            raise HTTPException(status_code=422, detail=tr("Der Titel enthält ungültige Zeichen."))
        note = ""
        if body.restore is not None:
            old = store.artifact_get(profile.id, artifact_id, body.restore)
            if old is None:
                raise HTTPException(status_code=404, detail=tr("Diese Version gibt es nicht mehr."))
            text = old["content"]
            note = tr("Version {n} wiederhergestellt", n=body.restore)
        elif body.content is not None:
            text = body.content
            note = tr("Selbst geändert")
        elif title:
            text = found["content"]
        else:
            raise HTTPException(status_code=422, detail=tr("Es gibt nichts zu speichern."))
        try:
            _, text = artifactlib.validate(found["kind"], found["language"], text)
        except ToolError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        done = store.artifact_update(profile.id, artifact_id, text, note, "user", title)
        if done is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return store.artifact_get(profile.id, artifact_id)

    @app.post("/api/artifacts/{artifact_id}/to-project", dependencies=[Depends(write_guard)])
    def artifact_to_project(artifact_id: str, profile: Profile = Depends(current_profile)) -> dict:
        """Die aktuelle Version als Datei im Projekt des Chats ablegen (Ordner „Artefakte/“); eine frühere Ablage wird ersetzt."""
        found = store.artifact_get(profile.id, artifact_id)
        if found is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        if not found["project_id"]:
            raise HTTPException(status_code=409, detail=tr("Dieser Chat gehört zu keinem Projekt."))
        name = pfiles.ARTIFACT_DIR + artifactlib.filename(found["title"], found["kind"], found["language"])
        try:
            saved = pfiles.save(store, profile.id, found["project_id"], name, found["content"].encode("utf-8"), origin="ai", text=found["content"])
        except pfiles.ProjectFileError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None
        return {"name": saved.name, "replaced": saved.replaced, "project_id": found["project_id"]}

    @app.delete("/api/artifacts/{artifact_id}", status_code=204, dependencies=[Depends(write_guard)])
    def delete_artifact(artifact_id: str, profile: Profile = Depends(current_profile)) -> Response:
        if not store.artifact_delete(profile.id, artifact_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    @app.get("/api/files/{file_id}")
    def download_file(file_id: str, profile: Profile = Depends(current_profile)) -> FileResponse:
        """Eine von der KI erzeugte Datei herunterladen (nur die eigene, solange sie nicht abgelaufen ist)."""
        found = store.outfile_open(profile.id, file_id)
        if found is None:
            raise HTTPException(status_code=404, detail=tr("Die Datei ist abgelaufen oder gehört nicht zu diesem Konto."))
        meta, path = found
        return FileResponse(
            path, media_type=meta["mime"], filename=meta["name"], content_disposition_type="attachment",
            headers={"Content-Security-Policy": "sandbox; default-src 'none'", "Cache-Control": "private, no-store"},
        )

    @app.get("/api/files/{file_id}/text")
    def file_text(file_id: str, profile: Profile = Depends(current_profile)) -> JSONResponse:
        """Inhalt einer erzeugten Datei für das Fenster neben dem Chat: Text zum Lesen und Bearbeiten, bei Office und PDF nur der enthaltene Text."""
        found = store.outfile_open(profile.id, file_id)
        info = store.outfile_info(profile.id, file_id)
        if found is None or info is None:
            raise HTTPException(status_code=404, detail=tr("Die Datei ist abgelaufen oder gehört nicht zu diesem Konto."))
        _, path = found
        try:
            shown = filepreview.describe(info["name"], path.read_bytes())
        except filepreview.PreviewError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from None
        latest = info["latest_id"] == info["id"]
        shown.update(id=info["id"], name=info["name"], size=info["size"], created_at=info["created_at"], expires_at=info["expires_at"], latest_id=info["latest_id"])
        shown["editable"] = bool(shown["editable"] and latest)
        shown["view"] = filepages.capability(info["name"])  # ``pages``/``sheets``: es gibt zusätzlich eine echte Vorschau (siehe ``/view``)
        return JSONResponse(shown, headers={"Cache-Control": "private, no-store"})

    @app.get("/api/files/{file_id}/versions")
    def file_versions(file_id: str, profile: Profile = Depends(current_profile)) -> dict:
        """Alle noch abrufbaren Fassungen einer Datei (``n`` zählt ab 1, die älteste zuerst)."""
        versions = store.outfile_versions(profile.id, file_id)
        if not versions:
            raise HTTPException(status_code=404, detail=tr("Die Datei ist abgelaufen oder gehört nicht zu diesem Konto."))
        last = len(versions)
        return {"current": file_id, "versions": [{**v, "n": n, "latest": n == last} for n, v in enumerate(versions, 1)]}

    @app.post("/api/files/{file_id}/restore", dependencies=[Depends(write_guard)])
    def file_restore(file_id: str, profile: Profile = Depends(current_profile)) -> dict:
        """Eine ältere Fassung wieder zur neuesten machen: Sie wird unverändert als neue Fassung unter demselben Namen abgelegt."""
        found = store.outfile_open(profile.id, file_id)
        info = store.outfile_info(profile.id, file_id)
        if found is None or info is None:
            raise HTTPException(status_code=404, detail=tr("Die Datei ist abgelaufen oder gehört nicht zu diesem Konto."))
        if info["latest_id"] == info["id"]:
            raise HTTPException(status_code=409, detail=tr("Das ist schon die neueste Fassung."))
        data = found[1].read_bytes()
        if store.outfile_usage(profile.id) + len(data) > MAX_PROFILE_BYTES:
            raise HTTPException(status_code=409, detail=tr("Der Speicher für erzeugte Dateien ist voll."))
        meta = store.outfile_add(profile.id, info["chat_id"], info["name"], info["mime"], data, settings.files_keep_days)
        if meta is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {"id": meta["id"], "name": meta["name"], "size": meta["size"]}

    @app.get("/api/files/{file_id}/view")
    async def file_view(file_id: str, profile: Profile = Depends(current_profile)) -> JSONResponse:
        """Echte Vorschau: Seitengrößen (PDF, Word, PowerPoint; die Bilder holt die Oberfläche je Seite) oder die Blätter einer Excel-Datei."""
        found = store.outfile_open(profile.id, file_id)
        if found is None:
            raise HTTPException(status_code=404, detail=tr("Die Datei ist abgelaufen oder gehört nicht zu diesem Konto."))
        meta, path = found
        mode = filepages.capability(meta["name"])
        if mode is None:
            raise HTTPException(status_code=415, detail=tr("Für diese Dateiart gibt es keine Seitenansicht."))
        data = await asyncio.to_thread(path.read_bytes)
        try:
            if mode == "sheets":
                payload = await asyncio.to_thread(filepages.sheets, data)
            else:
                pdf = await filepages.pdf_for(file_id, meta["name"], data)
                sizes, total = await asyncio.to_thread(filepages.page_sizes, pdf)
                payload = {"mode": "pages", "pages": sizes, "total": total}
        except filepages.ViewError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from None
        return JSONResponse(payload, headers={"Cache-Control": "private, no-store"})

    @app.get("/api/files/{file_id}/page/{number}")
    async def file_page(file_id: str, number: int, w: int = Query(filepages.DEFAULT_WIDTH, ge=1, le=10000), profile: Profile = Depends(current_profile)) -> Response:
        """Eine Seite als PNG (die Kennung einer Datei ändert sich mit jeder Fassung, deshalb bleiben gerade gezeichnete Seiten kurz im Speicher)."""
        found = store.outfile_open(profile.id, file_id)
        if found is None:
            raise HTTPException(status_code=404, detail=tr("Die Datei ist abgelaufen oder gehört nicht zu diesem Konto."))
        meta, path = found
        if filepages.capability(meta["name"]) != "pages":
            raise HTTPException(status_code=415, detail=tr("Für diese Dateiart gibt es keine Seitenansicht."))
        data = await asyncio.to_thread(path.read_bytes)
        try:
            pdf = await filepages.pdf_for(file_id, meta["name"], data)
            png = await asyncio.to_thread(filepages.render_page, pdf, number - 1, w, file_id)
        except filepages.ViewError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from None
        return Response(png, media_type="image/png", headers={"Content-Security-Policy": "sandbox; default-src 'none'", "X-Content-Type-Options": "nosniff"})

    @app.put("/api/files/{file_id}/text", dependencies=[Depends(write_guard)])
    def file_set_text(file_id: str, body: FileTextBody, profile: Profile = Depends(current_profile)) -> dict:
        """Die Person ändert eine Textdatei selbst: Es entsteht eine neue Fassung unter demselben Namen (die alte bleibt bis zum Ablauf abrufbar)."""
        info = store.outfile_info(profile.id, file_id)
        if info is None:
            raise HTTPException(status_code=404, detail=tr("Die Datei ist abgelaufen oder gehört nicht zu diesem Konto."))
        if info["latest_id"] != info["id"]:
            raise HTTPException(status_code=409, detail=tr("Es gibt eine neuere Fassung dieser Datei. Öffne die neueste, um sie zu ändern."))
        if not body.content.strip():
            raise HTTPException(status_code=422, detail=tr("Der Text darf nicht leer sein."))
        try:
            data = filepreview.encode(info["name"], body.content)
        except filepreview.PreviewError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        if store.outfile_usage(profile.id) + len(data) > MAX_PROFILE_BYTES:
            raise HTTPException(status_code=409, detail=tr("Der Speicher für erzeugte Dateien ist voll."))
        meta = store.outfile_add(profile.id, info["chat_id"], info["name"], info["mime"], data, settings.files_keep_days)
        if meta is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {"id": meta["id"], "name": meta["name"], "size": meta["size"]}

    @app.get("/api/chats/{chat_id}/messages")
    def messages(chat_id: str, profile: Profile = Depends(current_profile)) -> list[dict]:
        result = store.list_messages(profile.id, chat_id)
        if result is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return result

    @app.put("/api/chats/{chat_id}/answer", dependencies=[Depends(write_guard)])
    def choose_answer_version(chat_id: str, body: AnswerVersionBody, profile: Profile = Depends(current_profile)) -> dict:
        """Eine andere Fassung der letzten Antwort anzeigen (``index`` ab 1, wie ``‹ 2/3 ›`` zählt)."""
        run = runs.get((profile.id, chat_id))
        if run and not run.finished:
            raise HTTPException(status_code=409, detail=tr("Die Antwort läuft noch."))
        if not store.versions_select(profile.id, chat_id, body.index):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return store.versions_state(profile.id, chat_id) or {"index": 1, "total": 1}

    @app.get("/api/chats/{chat_id}/context")
    def chat_context(chat_id: str, profile: Profile = Depends(current_profile)) -> dict:
        """Notizen und Gedächtniseinträge, die die KI in diesem Chat im Projekt angelegt hat (die Oberfläche fragt damit beim Verschieben)."""
        if store.get_chat(profile.id, chat_id) is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        found = store.chat_context(profile.id, chat_id)
        return {"notes": [n["name"] for n in found["notes"]], "memories": [m["topic"] for m in found["memories"]]}

    @app.patch("/api/chats/{chat_id}", dependencies=[Depends(write_guard)])
    async def update_chat(
        chat_id: str, body: PatchChatBody, profile: Profile = Depends(current_profile)
    ) -> dict:
        current = store.get_chat(profile.id, chat_id)
        if current is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        if current.get("kind") == "incognito":  # weder anpinnen noch verschieben noch behalten: er wird beim Schließen gelöscht
            raise HTTPException(status_code=409, detail=tr("Ein Inkognito-Chat lässt sich nicht ändern."))
        source_project = current.get("project_id")
        if "project_id" in body.model_fields_set and not store.move_chat(
            profile.id, chat_id, body.project_id
        ):
            raise HTTPException(status_code=404, detail=tr("Projekt nicht gefunden"))
        if body.take_context and source_project and body.project_id and body.project_id != source_project:
            store.take_chat_context(profile.id, chat_id, source_project, body.project_id, body.take_context)
        if body.title is not None:
            title = " ".join(body.title.split())
            if not title:
                raise HTTPException(status_code=422, detail=tr("Titel fehlt"))
            store.rename_chat(profile.id, chat_id, title)
        if body.archived is not None:
            store.set_chat_archived(profile.id, chat_id, body.archived)
        if body.pinned is not None:  # Anpinnen holt den Chat aus dem Archiv
            store.set_chat_pinned(profile.id, chat_id, body.pinned)
        if body.keep:
            store.set_chat_kind(profile.id, chat_id, "")
        if body.unread is not None:
            store.set_chat_unread(profile.id, chat_id, body.unread)
            if not body.unread:
                notifier.spawn_clear(profile.id, chat_id)  # gelesen: Meldung von den Geräten nehmen
        return store.get_chat(profile.id, chat_id) or {}

    @app.delete("/api/chats/{chat_id}", status_code=204, dependencies=[Depends(write_guard)])
    def delete(chat_id: str, profile: Profile = Depends(current_profile)) -> Response:
        if not store.delete_chat(profile.id, chat_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        chat_allow.discard((profile.id, chat_id))
        github_allow.difference_update({k for k in github_allow if k[:2] == (profile.id, chat_id)})
        connector_allow.difference_update({k for k in connector_allow if k[:2] == (profile.id, chat_id)})
        server_allow.difference_update({k for k in server_allow if k[:2] == (profile.id, chat_id)})
        run = runs.pop((profile.id, chat_id), None)
        if run and not run.finished and run.task:
            run.task.cancel()  # niemand wartet mehr auf diese Antwort
        return Response(status_code=204)

    # ------------------------------------------------- Suche, Export, eigene Daten

    @app.get("/api/search")
    def search_chats(q: str = "", profile: Profile = Depends(current_profile)) -> list[dict]:
        """Volltextsuche in den eigenen Chats (Titel und Nachrichten)."""
        query = " ".join(q.split())
        if len(query) < 2:
            return []
        return store.search_chats(profile.id, query[:100])

    def download(data: bytes | str, name: str, media: str) -> Response:
        return Response(
            data, media_type=media,
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}", "Cache-Control": "private, no-store"},
        )

    @app.get("/api/chats/{chat_id}/export")
    def export_chat(chat_id: str, profile: Profile = Depends(current_profile)) -> Response:
        chat = store.get_chat(profile.id, chat_id)
        found = store.list_messages(profile.id, chat_id) if chat else None
        if chat is None or found is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        if chat.get("kind") == "incognito":
            raise HTTPException(status_code=409, detail=tr("Ein Inkognito-Chat lässt sich nicht exportieren."))
        project = next((p["name"] for p in store.list_projects(profile.id) if p["id"] == chat["project_id"]), "")
        text = exporter.chat_markdown(chat, found, project, settings.app_name)
        return download(text, exporter.safe_name(chat["title"]) + ".md", "text/markdown; charset=utf-8")

    @app.get("/api/export")
    async def export_all(profile: Profile = Depends(current_profile)) -> Response:
        """Alle eigenen Chats, Projekte, das persönliche Gedächtnis und die geplanten Aufgaben als ZIP."""
        if not export_limit.allow(profile.id):
            raise HTTPException(status_code=429, detail=tr("Bitte etwas später noch einmal versuchen."))
        data = await asyncio.to_thread(exporter.build_zip, store, profile.id, settings.app_name)
        stamp = datetime.now().strftime("%Y-%m-%d")
        return download(data, f"{exporter.safe_name(settings.app_name, 'HA Copilot')} Export {stamp}.zip", "application/zip")

    @app.post("/api/data/delete-chats", dependencies=[Depends(write_guard)])
    def delete_all_chats(body: DeleteChatsBody, profile: Profile = Depends(current_profile)) -> dict:
        """Alle eigenen Chats unwiderruflich löschen (Projekte, Gedächtnis und geplante Aufgaben bleiben)."""
        if body.confirm.strip().casefold() not in {word.casefold() for word in DELETE_WORDS}:
            raise HTTPException(status_code=422, detail=tr("Zur Bestätigung „{word}“ eingeben.", word=tr("LÖSCHEN")))
        if any(key[0] == profile.id and not run.finished for key, run in runs.items()):
            raise HTTPException(status_code=409, detail=tr("Es läuft noch eine Antwort. Bitte erst beenden oder abwarten."))
        count = store.delete_all_chats(profile.id)
        for key in [k for k in runs if k[0] == profile.id]:
            runs.pop(key, None)
        for allowed in (chat_allow, github_allow, connector_allow, server_allow):
            for key in [k for k in allowed if k[0] == profile.id]:
                allowed.discard(key)
        return {"deleted": count}

    # ------------------------------------------------------------ Chats teilen
    # Eine Freigabe ist ein Schnappschuss: Text zum Zeitpunkt des Teilens (ohne Anhänge, Werkzeugprotokolle und Gedächtnis-Hinweise).
    # „instance“: ein Link nur für angemeldete Personen dieser Instanz; wer ihn öffnet, sieht den Chat unter „Geteilt“ und kann ihn als Kopie weiterführen.
    # „public“: ein langer, nicht erratbarer Link ohne Anmeldung, nur lesen (siehe build_public_app).

    SHARE_MAX_CHARS = 2_000_000

    def sharing_or_404() -> str:
        if settings.sharing == "off":
            raise HTTPException(status_code=404, detail=tr("Nicht verfügbar"))
        return settings.sharing

    def public_ready() -> bool:
        return settings.sharing == "public" and bool(settings.public_base_url)

    def share_view(row: dict | None, viewers=None) -> dict | None:
        if row is None:
            return None
        viewers = viewers or store.share_viewers
        out = {"mode": row["mode"], "taken_at": row["taken_at"], "created_at": row["created_at"], "expires_at": row["expires_at"], "token": row["token"]}
        if row["mode"] == "public":
            out["url"] = f"{settings.public_base_url}/s/{row['token']}"
            out["opens"] = row.get("opens", 0)
        else:
            out["url"] = f"{settings.public_base_url}/?share={row['token']}" if settings.public_base_url else ""
            out["viewers"] = [
                {"name": owner_label(v["profile_id"]), "first_at": v["first_at"], "last_at": v["last_at"], "opens": v["opens"]}
                for v in viewers(row["id"])
            ]
        return out

    def shared_chat(profile: Profile, chat_id: str) -> dict:
        chat = store.get_chat(profile.id, chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        if chat.get("kind"):
            raise HTTPException(status_code=409, detail=tr("Dieser Chat lässt sich nicht teilen."))
        return chat

    def owner_label(profile_id: str) -> str:
        known = registry.by_id(profile_id) if registry is not None else None
        return (known.label or known.id) if known else profile_id

    @app.get("/api/chats/{chat_id}/share")
    def get_share(chat_id: str, profile: Profile = Depends(current_profile)) -> dict:
        sharing_or_404()
        shared_chat(profile, chat_id)
        return {
            "sharing": settings.sharing, "public_available": public_ready(),
            "instance": share_view(store.share_get(profile.id, chat_id, "instance")),
            "public": share_view(store.share_get(profile.id, chat_id, "public")),
        }

    def take_share(profile: Profile, chat_id: str, mode: str, expires_days: int | None) -> dict:
        sharing_or_404()
        shared_chat(profile, chat_id)
        if mode == "public":
            if settings.sharing != "public":
                raise HTTPException(status_code=403, detail=tr("Öffentliche Links sind nicht erlaubt."))
            if not settings.public_base_url:
                raise HTTPException(status_code=409, detail=tr("Dafür ist der Domain-Zugang nötig, und der ist nicht eingerichtet."))
        snap = store.share_snapshot(profile.id, chat_id)
        if snap is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        title, messages = snap
        if not messages:
            raise HTTPException(status_code=422, detail=tr("Der Chat ist noch leer."))
        if sum(len(m["content"]) for m in messages) > SHARE_MAX_CHARS:
            raise HTTPException(status_code=422, detail=tr("Der Chat ist zu lang zum Teilen."))
        row = store.share_upsert(profile.id, chat_id, mode, title, messages, expires_days)
        return share_view(row) or {}

    @app.post("/api/chats/{chat_id}/share", dependencies=[Depends(write_guard)])
    def create_share(chat_id: str, body: ShareBody, profile: Profile = Depends(current_profile)) -> dict:
        fresh = body.expires_days is None and not store.share_get(profile.id, chat_id, body.mode)
        return take_share(profile, chat_id, body.mode, (30 if body.mode == "public" else 0) if fresh else body.expires_days)

    @app.post("/api/chats/{chat_id}/share/refresh", dependencies=[Depends(write_guard)])
    def refresh_share(chat_id: str, body: ShareModeBody, profile: Profile = Depends(current_profile)) -> dict:
        sharing_or_404()
        if store.share_get(profile.id, chat_id, body.mode) is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return take_share(profile, chat_id, body.mode, None)

    @app.delete("/api/chats/{chat_id}/share/{mode}", status_code=204, dependencies=[Depends(write_guard)])
    def revoke_share(chat_id: str, mode: Literal["instance", "public"], profile: Profile = Depends(current_profile)) -> Response:
        if not store.share_delete(profile.id, chat_id, mode):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    @app.get("/api/shared")
    def list_shared(profile: Profile = Depends(current_profile)) -> list[dict]:
        """Chats anderer Personen, deren Link diese Person geöffnet hat (nur Titel, Person und Stand)."""
        sharing_or_404()
        return [
            {"id": r["id"], "title": r["title"], "owner": owner_label(r["profile_id"]), "taken_at": r["taken_at"], "opened_at": r["opened_at"]}
            for r in store.shares_opened_by(profile.id)
        ]

    @app.post("/api/shared/open", dependencies=[Depends(write_guard)])
    def open_shared(body: ShareOpenBody, profile: Profile = Depends(current_profile)) -> dict:
        """Link (oder nur den Code) einer Freigabe öffnen: der Chat erscheint danach unter „Geteilt“."""
        sharing_or_404()
        found = SHARE_TOKEN.search(body.token)
        row = store.share_open(profile.id, found.group(0)) if found else None
        if row is None and found:
            shared = store.artifact_share_open(profile.id, found.group(0))
            if shared is not None:
                return {"id": shared["id"], "kind": "artifact", "title": shared["title"], "owner": owner_label(shared["profile_id"]), "taken_at": shared["taken_at"], "mine": shared["own"]}
        if row is None:
            raise HTTPException(status_code=404, detail=tr("Der Link gilt nicht (mehr)."))
        return {"id": row["id"], "title": row["title"], "owner": owner_label(row["profile_id"]), "taken_at": row["taken_at"], "mine": row["own"]}

    @app.delete("/api/shared/{share_id}", status_code=204, dependencies=[Depends(write_guard)])
    def remove_shared(share_id: str, profile: Profile = Depends(current_profile)) -> Response:
        """Einen geteilten Chat aus der eigenen Liste „Geteilt“ entfernen (der Link holt ihn jederzeit zurück)."""
        sharing_or_404()
        if not store.share_access_remove(profile.id, share_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    def readable_share(profile: Profile, share_id: str) -> dict:
        row = store.share_read(share_id=share_id)
        if row is None or (row["profile_id"] != profile.id and not store.share_has_access(profile.id, share_id)):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return row

    @app.get("/api/shared/{share_id}")
    def read_shared(share_id: str, profile: Profile = Depends(current_profile)) -> dict:
        sharing_or_404()
        row = readable_share(profile, share_id)
        return {"id": row["id"], "title": row["title"], "owner": owner_label(row["profile_id"]), "taken_at": row["taken_at"],
                "mine": row["profile_id"] == profile.id, "messages": row["messages"]}

    @app.post("/api/shared/{share_id}/copy", status_code=201, dependencies=[Depends(write_guard)])
    def copy_shared(share_id: str, profile: Profile = Depends(current_profile)) -> dict:
        """Als eigene Kopie weiterführen: ein neuer Chat der Person mit dem geteilten Text. Er läuft mit ihren Rechten und ihrem Gedächtnis."""
        sharing_or_404()
        row = readable_share(profile, share_id)
        if not row["messages"]:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return store.import_chat(profile.id, _title_from(tr("Kopie: {title}", title=row["title"])), row["messages"])

    # ------------------------------------------------------------ Artefakte teilen
    # Wie Chats ein Stand vom Zeitpunkt des Teilens, aber nur als Text: Wer den Link öffnet, sieht den Code und kann ihn kopieren,
    # nie eine ausgeführte Seite. Die Links liegen im selben Adressraum wie die der Chats (``/s/<Code>``, ``?share=<Code>``).

    def owned_artifact(profile: Profile, art_id: str) -> dict:
        found = store.artifact_get(profile.id, art_id)
        if found is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return found

    def artifact_share_view(row: dict | None) -> dict | None:
        out = share_view(row, store.artifact_share_viewers)
        if out is not None:
            out["version"] = row["version"]
        return out

    @app.get("/api/artifacts/{artifact_id}/share")
    def get_artifact_share(artifact_id: str, profile: Profile = Depends(current_profile)) -> dict:
        sharing_or_404()
        owned_artifact(profile, artifact_id)
        return {
            "sharing": settings.sharing, "public_available": public_ready(),
            "instance": artifact_share_view(store.artifact_share_get(profile.id, artifact_id, "instance")),
            "public": artifact_share_view(store.artifact_share_get(profile.id, artifact_id, "public")),
        }

    def take_artifact_share(profile: Profile, artifact_id: str, mode: str, expires_days: int | None) -> dict:
        sharing_or_404()
        owned_artifact(profile, artifact_id)
        if mode == "public":
            if settings.sharing != "public":
                raise HTTPException(status_code=403, detail=tr("Öffentliche Links sind nicht erlaubt."))
            if not settings.public_base_url:
                raise HTTPException(status_code=409, detail=tr("Dafür ist der Domain-Zugang nötig, und der ist nicht eingerichtet."))
        row = store.artifact_share_upsert(profile.id, artifact_id, mode, expires_days)
        if row is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return artifact_share_view(row) or {}

    @app.post("/api/artifacts/{artifact_id}/share", dependencies=[Depends(write_guard)])
    def create_artifact_share(artifact_id: str, body: ShareBody, profile: Profile = Depends(current_profile)) -> dict:
        fresh = body.expires_days is None and not store.artifact_share_get(profile.id, artifact_id, body.mode)
        return take_artifact_share(profile, artifact_id, body.mode, (30 if body.mode == "public" else 0) if fresh else body.expires_days)

    @app.post("/api/artifacts/{artifact_id}/share/refresh", dependencies=[Depends(write_guard)])
    def refresh_artifact_share(artifact_id: str, body: ShareModeBody, profile: Profile = Depends(current_profile)) -> dict:
        sharing_or_404()
        if store.artifact_share_get(profile.id, artifact_id, body.mode) is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return take_artifact_share(profile, artifact_id, body.mode, None)

    @app.delete("/api/artifacts/{artifact_id}/share/{mode}", status_code=204, dependencies=[Depends(write_guard)])
    def revoke_artifact_share(artifact_id: str, mode: Literal["instance", "public"], profile: Profile = Depends(current_profile)) -> Response:
        if not store.artifact_share_delete(profile.id, artifact_id, mode):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    @app.get("/api/shared-artifacts")
    def list_shared_artifacts(profile: Profile = Depends(current_profile)) -> list[dict]:
        """Artefakte anderer Personen, deren Link diese Person geöffnet hat (ohne Text)."""
        sharing_or_404()
        return [
            {"id": r["id"], "title": r["title"], "kind": r["kind"], "language": r["language"], "owner": owner_label(r["profile_id"]),
             "taken_at": r["taken_at"], "opened_at": r["opened_at"]}
            for r in store.artifact_shares_opened_by(profile.id)
        ]

    @app.get("/api/shared-artifacts/{share_id}")
    def read_shared_artifact(share_id: str, profile: Profile = Depends(current_profile)) -> dict:
        sharing_or_404()
        row = store.artifact_share_read(share_id=share_id)
        if row is None or (row["profile_id"] != profile.id and not store.artifact_share_has_access(profile.id, share_id)):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {
            "id": row["id"], "title": row["title"], "kind": row["kind"], "language": row["language"], "content": row["content"], "version": row["version"],
            "owner": owner_label(row["profile_id"]), "taken_at": row["taken_at"], "mine": row["profile_id"] == profile.id,
            "filename": artifactlib.filename(row["title"], row["kind"], row["language"]),
        }

    @app.delete("/api/shared-artifacts/{share_id}", status_code=204, dependencies=[Depends(write_guard)])
    def remove_shared_artifact(share_id: str, profile: Profile = Depends(current_profile)) -> Response:
        sharing_or_404()
        if not store.artifact_share_access_remove(profile.id, share_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    @app.get("/api/artifacts")
    def list_artifacts(
        shared: bool = False, q: str = Query(default="", max_length=100), kind: Literal["", "html", "svg", "markdown", "code", "mermaid"] = "",
        project: str = Query(default="", max_length=64), profile: Profile = Depends(current_profile),
    ) -> list[dict]:
        """Alle Artefakte der Person (ohne Inhalt) für die Bibliothek: Suche in Titel und Inhalt (`q`), Filter nach Art und Projekt (`none` = ohne Projekt);
        `shared` = Wege, auf denen sie gerade geteilt sind, mit `shared=true` nur die geteilten."""
        modes = store.artifact_share_modes(profile.id) if settings.sharing != "off" else {}
        found = store.artifact_list(profile.id, query=q.strip(), kind=kind, project=project or None)
        items = [{**a, "shared": modes.get(a["id"], [])} for a in found]
        return [a for a in items if a["shared"]] if shared else items

    # ------------------------------------------------------------ Projektkontext

    @app.get("/api/projects/{project_id}/knowledge")
    def list_knowledge(project_id: str, profile: Profile = Depends(current_profile)) -> dict:
        files = store.list_knowledge(profile.id, project_id)
        if files is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        chars = sum(f["size"] for f in files)
        return {"files": files, "chars": chars, "max_files": knowlib.MAX_FILES, "max_chars": knowlib.MAX_PROJECT_CHARS}

    @app.post("/api/projects/{project_id}/knowledge", dependencies=[Depends(write_guard)])
    async def add_knowledge(project_id: str, body: KnowledgeBody, profile: Profile = Depends(current_profile)) -> dict:
        if store.get_project(profile.id, project_id) is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        no_text: list[str] = []
        try:
            data = knowlib.decode_upload(body.data)
            body.data = ""
            try:
                items, skipped = await asyncio.to_thread(knowlib.expand, body.name, data)
            except knowlib.KnowledgeError as exc:
                # Bilder, Scans und andere Dateien ohne Text bleiben als Original im Projekt (Platzhalter im Inhaltsverzeichnis)
                if data.startswith(b"PK\x03\x04") or not data or len(data) > pfiles.FILE_MAX_BYTES:  # ZIP und kaputte Office-Dateien: Meldung wie bisher
                    raise
                try:
                    saved = pfiles.save(store, profile.id, project_id, body.name, data, origin="upload", text="")
                except pfiles.ProjectFileError as inner:
                    raise knowlib.KnowledgeError(str(inner)) from None
                return {"added": [saved.name], "skipped": [], "no_text": [saved.name]}
        except knowlib.KnowledgeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        existing = {f["name"].lower(): f["size"] for f in store.list_knowledge(profile.id, project_id) or []}
        count, chars = len(existing), sum(existing.values())
        added: list[str] = []
        single = len(items) == 1 and not knowlib._is_zip_archive(data) and len(data) <= pfiles.FILE_MAX_BYTES
        for name, text in items:
            if single:  # eine einzelne Datei (Word, Excel, PDF, Text): das Original bleibt zusätzlich erhalten
                try:
                    saved = pfiles.save(store, profile.id, project_id, name, data, origin="upload", text=text)
                except pfiles.ProjectFileError as exc:
                    skipped.append({"name": name, "reason": str(exc)})
                else:
                    added.append(saved.name)
                continue
            old = existing.get(name.lower())
            if old is None and count >= knowlib.MAX_FILES:
                skipped.append({"name": name, "reason": tr("Dateilimit erreicht ({max})", max=knowlib.MAX_FILES)})
                continue
            if chars - (old or 0) + len(text) > knowlib.MAX_PROJECT_CHARS:
                skipped.append({"name": name, "reason": tr("Speichergrenze des Projekts erreicht")})
                continue
            if store.add_knowledge(profile.id, project_id, name, text) is None:
                raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
            if old is None:
                count += 1
            chars += len(text) - (old or 0)
            existing[name.lower()] = len(text)
            added.append(name)
        if not added and not skipped:
            raise HTTPException(status_code=422, detail=tr("Nichts übernommen"))
        return {"added": added, "skipped": skipped[:50], "no_text": no_text}

    @app.get("/api/projects/{project_id}/knowledge/{knowledge_id}/file")
    def download_project_file(project_id: str, knowledge_id: int, profile: Profile = Depends(current_profile)) -> FileResponse:
        """Das Original einer Projektdatei herunterladen (nur der Besitzer des Projekts)."""
        found = store.knowledge_file_open(profile.id, project_id, knowledge_id)
        if found is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        meta, path = found
        return FileResponse(
            path, media_type=meta["mime"] or "application/octet-stream", filename=meta["name"].rsplit("/", 1)[-1], content_disposition_type="attachment",
            headers={"Content-Security-Policy": "sandbox; default-src 'none'", "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
        )

    KNOWLEDGE_VIEW_CHARS = 200_000

    @app.get("/api/projects/{project_id}/knowledge/{knowledge_id}/text")
    def knowledge_text(project_id: str, knowledge_id: int, profile: Profile = Depends(current_profile)) -> JSONResponse:
        """Text einer Datei des Projektkontexts (Ansicht in der Oberfläche); nur der Besitzer des Projekts."""
        row = store.knowledge_text(profile.id, project_id, knowledge_id, KNOWLEDGE_VIEW_CHARS)
        if row is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        row["truncated"] = row["size"] > KNOWLEDGE_VIEW_CHARS
        row["editable"] = not row["has_file"] and row["size"] <= KNOWLEDGE_EDIT_CHARS
        row["ai"] = context_is_ai_note(row)
        return JSONResponse(row, headers={"Cache-Control": "private, no-store"})

    @app.put("/api/projects/{project_id}/knowledge/{knowledge_id}/text", dependencies=[Depends(write_guard)])
    def knowledge_set_text(project_id: str, knowledge_id: int, body: KnowledgeTextBody, profile: Profile = Depends(current_profile)) -> dict:
        """Text einer Datei ohne Original ändern (Notizen der KI und hochgeladene Textdateien)."""
        current = store.knowledge_text(profile.id, project_id, knowledge_id, 1)
        if current is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        if current["has_file"]:
            raise HTTPException(status_code=422, detail=tr("Diese Datei hat ein gespeichertes Original und lässt sich hier nicht bearbeiten."))
        text = body.content.replace("\r\n", "\n").replace("\r", "\n")
        if not text.strip():
            raise HTTPException(status_code=422, detail=tr("Der Text darf nicht leer sein."))
        total_files, total_chars = store.knowledge_totals(profile.id, project_id)
        if len(text) > knowlib.MAX_FILE_CHARS or total_chars - current["size"] + len(text) > knowlib.MAX_PROJECT_CHARS:
            raise HTTPException(status_code=422, detail=tr("Speichergrenze des Projekts erreicht"))
        saved = store.knowledge_set_text(profile.id, project_id, knowledge_id, text)
        if saved is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return saved

    @app.post("/api/chats/{chat_id}/files/{file_id}/to-project", dependencies=[Depends(write_guard)])
    async def file_to_project(chat_id: str, file_id: str, profile: Profile = Depends(current_profile)) -> dict:
        """Eine Datei aus diesem Chat im Projekt des Chats ablegen (Knopf an der Dateikarte)."""
        if store.get_chat(profile.id, chat_id) is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        project_id = store.chat_project_id(profile.id, chat_id)
        if project_id is None:
            raise HTTPException(status_code=422, detail=tr("Dieser Chat gehört zu keinem Projekt."))
        found = store.outfile_open(profile.id, file_id)
        if found is None or not any(f["id"] == file_id for f in store.outfile_list(profile.id, chat_id)):
            raise HTTPException(status_code=404, detail=tr("Die Datei ist abgelaufen oder gehört nicht zu diesem Chat."))
        meta, path = found
        try:
            saved = await asyncio.to_thread(
                lambda: pfiles.save(store, profile.id, project_id, meta["name"], path.read_bytes(), origin="ai")
            )
        except pfiles.ProjectFileError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        return {"name": saved.name, "replaced": saved.replaced, "has_text": saved.has_text}

    @app.delete("/api/projects/{project_id}/knowledge/{knowledge_id}", status_code=204, dependencies=[Depends(write_guard)])
    def delete_knowledge(project_id: str, knowledge_id: int, profile: Profile = Depends(current_profile)) -> Response:
        if not store.delete_knowledge(profile.id, project_id, knowledge_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    # ------------------------------------------------------------------- Skills

    def skill_view(row: dict) -> dict:
        return {
            "id": row["id"], "name": row["name"], "description": row["description"], "enabled": bool(row["enabled"]),
            "origin": row["origin"], "imported": row["origin"] == "imported", "size": row["size"], "files": row["files"],
            "updated_at": row["updated_at"],
        }

    def store_skill(profile: Profile, pkg: skilllib.Package, origin: str) -> dict:
        if not store.skill_exists(profile.id, pkg.name) and store.skill_count(profile.id) >= skilllib.PER_PERSON:
            raise HTTPException(status_code=422, detail=tr("Es sind höchstens {n} Skills je Person möglich.", n=skilllib.PER_PERSON))
        return skill_view(store.skill_save(profile.id, pkg.name, pkg.description, pkg.files, origin=origin))

    @app.get("/api/skills")
    def list_skills(profile: Profile = Depends(current_profile)) -> dict:
        rows = store.skill_list(profile.id)
        have = {r["name"]: r["origin"] for r in rows}
        return {
            "standard": skilllib.standard_list(),
            "recommended": [{**r, "installed": have.get(r["name"]) == "recommended", "taken": r["name"] in have and have[r["name"]] != "recommended"} for r in skilllib.recommended_list()],
            "categories": skilllib.recommended_categories(),
            "skills": [skill_view(r) for r in rows],
            "max": skilllib.PER_PERSON,
        }

    @app.get("/api/skills/standard/{name}")
    def standard_skill(name: str, profile: Profile = Depends(current_profile)) -> dict:
        text = skilllib.standard_text(name)
        if text is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {"name": name, "text": text}

    @app.get("/api/skills/recommended/{skill_id}")
    def recommended_skill(skill_id: str, profile: Profile = Depends(current_profile)) -> dict:
        pkg = skilllib.recommended_package(skill_id)
        if pkg is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {
            "id": skill_id, "skill_md": pkg.files["SKILL.md"],
            "files_list": [{"path": p, "size": len(t)} for p, t in pkg.files.items()],
            "license_text": pkg.files.get("LICENSE.txt", ""),
        }

    @app.get("/api/skills/recommended/{skill_id}/file")
    def recommended_skill_file(skill_id: str, path: str, profile: Profile = Depends(current_profile)) -> dict:
        pkg = skilllib.recommended_package(skill_id)
        if pkg is None or path not in pkg.files:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {"path": path, "text": pkg.files[path]}

    @app.post("/api/skills/recommended/{skill_id}", dependencies=[Depends(write_guard)])
    def add_recommended_skill(skill_id: str, profile: Profile = Depends(current_profile)) -> dict:
        pkg = skilllib.recommended_package(skill_id)
        if pkg is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        if store.skill_exists(profile.id, pkg.name):
            raise HTTPException(status_code=409, detail=tr("Ein Skill mit diesem Namen gibt es schon."))
        return store_skill(profile, pkg, "recommended")

    def skill_preview(pkg: skilllib.Package, profile: Profile) -> dict:
        _, _, text = skilllib.parse_skill_md(pkg.files["SKILL.md"])
        return {
            "name": pkg.name, "description": pkg.description, "size": pkg.size,
            "files": [{"path": p, "size": len(t)} for p, t in sorted(pkg.files.items())],
            "warnings": pkg.warnings, "skipped": pkg.skipped[:50],
            "replaces": store.skill_exists(profile.id, pkg.name),
            "excerpt": text.strip()[:600],
        }

    @app.post("/api/skills/preview", dependencies=[Depends(write_guard)])
    async def preview_skill(body: SkillUploadBody, profile: Profile = Depends(current_profile)) -> dict:
        try:
            pkg = await asyncio.to_thread(skilllib.parse_upload, body.name, skilllib.decode(body.data))
        except skilllib.SkillError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        body.data = ""
        return skill_preview(pkg, profile)

    @app.post("/api/skills/github", dependencies=[Depends(write_guard)])
    async def preview_github_skill(body: SkillGithubBody, profile: Profile = Depends(current_profile)) -> dict:
        """Skill von einem öffentlichen GitHub-Link holen und prüfen; gespeichert wird erst nach der Vorschau (``POST /api/skills`` mit ``data``)."""
        try:
            got = await skills_github.fetch(body.url)
            pkg = await asyncio.to_thread(skilllib.parse_upload, "skill.zip", got.data)
        except skilllib.SkillError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        pkg.skipped = [*got.skipped, *pkg.skipped]
        return {**skill_preview(pkg, profile), "data": base64.b64encode(got.data).decode("ascii"), "file": f"{pkg.name}.skill", "source": got.source}

    @app.post("/api/skills", dependencies=[Depends(write_guard)])
    async def import_skill(body: SkillUploadBody, profile: Profile = Depends(current_profile)) -> dict:
        try:
            pkg = await asyncio.to_thread(skilllib.parse_upload, body.name, skilllib.decode(body.data))
        except skilllib.SkillError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        body.data = ""
        return {**store_skill(profile, pkg, "imported"), "warnings": pkg.warnings, "skipped": pkg.skipped[:50]}

    @app.post("/api/skills/new", dependencies=[Depends(write_guard)])
    def new_skill(body: SkillWriteBody, profile: Profile = Depends(current_profile)) -> dict:
        try:
            pkg = skilllib.build(body.name, body.description, body.instructions)
        except skilllib.SkillError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        return store_skill(profile, pkg, "own")

    @app.get("/api/skills/{skill_id}")
    def get_skill(skill_id: int, profile: Profile = Depends(current_profile)) -> dict:
        row = store.skill_get(profile.id, skill_id)
        if row is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {**skill_view(row), "files_list": [{"path": p, "size": len(t)} for p, t in row["files"].items()], "skill_md": row["files"].get("SKILL.md", "")}

    @app.get("/api/skills/{skill_id}/file")
    def get_skill_file(skill_id: int, path: str, profile: Profile = Depends(current_profile)) -> dict:
        row = store.skill_get(profile.id, skill_id)
        if row is None or path not in row["files"]:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {"path": path, "text": row["files"][path]}

    @app.get("/api/skills/{skill_id}/export")
    def export_skill(skill_id: int, profile: Profile = Depends(current_profile)) -> Response:
        row = store.skill_get(profile.id, skill_id)
        if row is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        data = skilllib.to_zip(row["name"], row["files"])
        return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{row["name"]}.skill"'})

    @app.patch("/api/skills/{skill_id}", dependencies=[Depends(write_guard)])
    def patch_skill(skill_id: int, body: SkillPatchBody, profile: Profile = Depends(current_profile)) -> dict:
        if not store.skill_set_enabled(profile.id, skill_id, body.enabled):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return {"id": skill_id, "enabled": body.enabled}

    @app.delete("/api/skills/{skill_id}", status_code=204, dependencies=[Depends(write_guard)])
    def delete_skill(skill_id: int, profile: Profile = Depends(current_profile)) -> Response:
        if not store.skill_delete(profile.id, skill_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    # ------------------------------------------------------------------ Plugins

    plugin_service = pluginlib.PluginService(store, connectors)
    plugin_limit = RateLimiter(30, 600)  # Hinzufügen und GitHub-Abruf: nicht im Sekundentakt

    def plugin_call_limit(profile: Profile) -> None:
        if not plugin_limit.allow(profile.id):
            raise HTTPException(status_code=429, detail=tr("Zu viele Versuche. Bitte in ein paar Minuten noch einmal."))

    def plugin_fail(exc: Exception) -> HTTPException:
        return HTTPException(status_code=getattr(exc, "status", 422), detail=str(exc))

    @app.get("/api/plugins")
    def plugins_list(profile: Profile = Depends(current_profile)) -> dict:
        return {
            "catalog": plugin_service.catalog(profile.id),
            "mine": plugin_service.mine(profile.id),
            "checked": package_catalog.checked(),
            "max": pluginlib.MAX_PLUGINS,
            "connector_access": connectors.level(profile.id) >= 1,
            "can_connectors": connectors.can_create(profile.id)["private"],
            "auth_choices": list(pluginlib.AUTH_CHOICES),
        }

    @app.post("/api/plugins/catalog/{plugin_id}", dependencies=[Depends(write_guard)])
    async def plugin_install(plugin_id: str, profile: Profile = Depends(current_profile)) -> dict:
        plugin_call_limit(profile)
        try:
            return await plugin_service.install(profile.id, plugin_id)
        except pluginlib.PluginError as exc:
            raise plugin_fail(exc) from None

    @app.post("/api/plugins/github", dependencies=[Depends(write_guard)])
    async def plugin_github_preview(body: SkillGithubBody, profile: Profile = Depends(current_profile)) -> dict:
        """Claude-Plugin von einem öffentlichen GitHub-Link holen und prüfen; übernommen wird erst nach der Vorschau (``POST /api/plugins/import``)."""
        plugin_call_limit(profile)
        try:
            got = await plugins_github.fetch(body.url)
            preview = await asyncio.to_thread(plugin_service.preview_import, profile.id, got.data, pluginlib.fallback_name(got.source), got.source)
        except (skilllib.SkillError, pluginlib.PluginError) as exc:
            raise plugin_fail(exc) from None
        preview["skipped"] = [*got.skipped, *preview["skipped"]][:50]
        preview["ignored"] = got.ignored
        return {**preview, "data": base64.b64encode(got.data).decode("ascii")}

    @app.post("/api/plugins/import", dependencies=[Depends(write_guard)])
    async def plugin_import(body: PluginImportBody, profile: Profile = Depends(current_profile)) -> dict:
        plugin_call_limit(profile)
        try:
            raw = skilllib.decode(body.data)
            body.data = ""
            return await plugin_service.commit_import(
                profile.id, raw, pluginlib.fallback_name(body.source), body.source, body.skills, [s.model_dump() for s in body.servers],
            )
        except (skilllib.SkillError, pluginlib.PluginError) as exc:
            raise plugin_fail(exc) from None

    @app.delete("/api/plugins/{plugin_id}", dependencies=[Depends(write_guard)])
    def plugin_remove(plugin_id: int, profile: Profile = Depends(current_profile)) -> dict:
        try:
            return plugin_service.remove(profile.id, plugin_id)
        except pluginlib.PluginError as exc:
            raise plugin_fail(exc) from None

    # --------------------------------------------------------------- Gedächtnis

    def memory_free(scope: str, profile_id: str) -> int | None:
        """Wie viele neue Einträge noch passen; ``None`` = unbegrenzt (``chat.memory_max_entries`` unter 1)."""
        limit = settings.memory_max_entries
        return None if limit <= 0 else max(0, limit - store.memory_count(scope, profile_id))

    def memory_enabled_or_404() -> None:
        if not settings.memory_enabled:
            raise HTTPException(status_code=404, detail=tr("Nicht verfügbar"))

    @app.get("/api/memory")
    def get_memory(profile: Profile = Depends(current_profile)) -> dict:
        memory_enabled_or_404()
        names = {p.id: (p.label or p.id) for p in settings.profiles}
        household = [{**m, "by": names.get(m["author"], "")} for m in store.memory_list("household", auto=False)]
        projects = []
        for pr in store.list_projects(profile.id):
            entries = store.project_memory_list(profile.id, pr["id"]) or []
            projects.append({"id": pr["id"], "name": pr["name"], "entries": entries})
        out = {
            "household": household,
            "person": store.memory_list("person", profile.id),
            "projects": projects,
            "household_write": household_writable(profile),
            "instructions": store.profile_instructions(profile.id),
            "instructions_max": INSTRUCTIONS_MAX,
        }
        if overview_allowed(profile):
            out["overview"] = {"status": scan_status(), "entries": store.memory_list("household", auto=True)}
        return out

    @app.get("/api/overview")
    def get_overview(profile: Profile = Depends(current_profile)) -> dict:
        """Stand des Smarthome-Überblicks (für den Hinweis oben und die Fortschrittsanzeige)."""
        if not overview_allowed(profile):
            raise HTTPException(status_code=404, detail=tr("Nicht verfügbar"))
        return {"status": scan_status()}

    @app.post("/api/overview/scan", dependencies=[Depends(write_guard)])
    async def scan_overview(profile: Profile = Depends(current_profile)) -> dict:
        """Den Überblick jetzt neu einlesen (läuft im Hintergrund)."""
        if not overview_allowed(profile):
            raise HTTPException(status_code=404, detail=tr("Nicht verfügbar"))
        if not scanner.running:
            if not scan_limit.allow(profile.id):
                raise HTTPException(status_code=429, detail=tr("Bitte einen Moment warten."))
            scanner.start("manual")
        return {"status": scan_status()}

    def project_memory_check(profile: Profile, project_id: str) -> None:
        """Das Projekt muss dieser Person gehören; sonst 404 (wie bei allen Projektdaten)."""
        if not project_id or store.project_memory_list(profile.id, project_id) is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))

    def memory_write_rules(profile: Profile, scope: str, project_id: str, topic: str, content: str, secrets: bool = True) -> None:
        if scope == "household" and not household_writable(profile):
            raise HTTPException(status_code=403, detail=tr("Das Haushaltsgedächtnis darfst du nicht ändern."))
        if scope == "project":
            project_memory_check(profile, project_id)
        if not 2 <= len(topic) <= TOPIC_MAX:
            raise HTTPException(status_code=422, detail=tr("Thema fehlt"))
        if _RESERVED.match(topic):
            raise HTTPException(status_code=422, detail=tr(RESERVED_TEXT))
        if secrets and (_SECRET.search(topic) or _SECRET.search(content)):
            raise HTTPException(status_code=422, detail=tr("Zugangsdaten, Schlüssel und Kontonummern werden nicht im Gedächtnis gespeichert."))

    def memory_put(profile: Profile, scope: str, project_id: str, topic: str, content: str, origin: str) -> dict:
        if scope == "project":
            limit = settings.memory_max_entries
            if limit > 0 and store.project_memory_get(profile.id, project_id, topic) is None and store.project_memory_count(profile.id, project_id) >= limit:
                raise HTTPException(status_code=422, detail=tr("Das Projektgedächtnis ist voll ({n} Einträge).", n=limit))
            return store.project_memory_save(profile.id, project_id, topic, content, profile.id, origin) or {}
        return store.memory_save(scope, profile.id, topic, content, profile.id, origin)

    @app.post("/api/memory", dependencies=[Depends(write_guard)])
    def save_memory(body: MemoryBody, profile: Profile = Depends(current_profile)) -> dict:
        memory_enabled_or_404()
        topic = " ".join(body.topic.split())
        content = body.content.strip()
        memory_write_rules(profile, body.scope, body.project_id, topic, content, secrets=False)  # eigene Einträge der Person: wie bisher keine Prüfung
        return memory_put(profile, body.scope, body.project_id, topic, content, "manual")

    @app.delete("/api/projects/{project_id}/memory/{memory_id}", status_code=204, dependencies=[Depends(write_guard)])
    def delete_project_memory(project_id: str, memory_id: int, profile: Profile = Depends(current_profile)) -> Response:
        memory_enabled_or_404()
        project_memory_check(profile, project_id)
        if not store.project_memory_delete(profile.id, project_id, memory_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    @app.post("/api/memory/undo", dependencies=[Depends(write_guard)])
    def undo_memory(body: MemoryUndoBody, profile: Profile = Depends(current_profile)) -> dict:
        """„Rückgängig“ unter einer Antwort: nur, solange der Eintrag noch so ist, wie die KI ihn hinterlassen hat."""
        memory_enabled_or_404()
        topic = " ".join(body.topic.split())
        if body.scope == "household" and not household_writable(profile):
            raise HTTPException(status_code=403, detail=tr("Das Haushaltsgedächtnis darfst du nicht ändern."))
        if body.scope == "project":
            project_memory_check(profile, body.project_id)
            current = store.project_memory_get(profile.id, body.project_id, topic)
        else:
            current = store.memory_get(body.scope, profile.id, topic)
        if (current["content"] if current else None) != body.now:
            raise HTTPException(status_code=409, detail=tr("Der Eintrag wurde inzwischen geändert. Öffne das Gedächtnis, um ihn anzupassen."))
        if body.prev is None:  # die KI hat den Eintrag neu angelegt: wieder entfernen
            if body.scope == "project":
                store.project_memory_delete(profile.id, body.project_id, topic=topic)
            else:
                store.memory_delete_topic(body.scope, profile.id, topic)
            return {"restored": False}
        memory_write_rules(profile, body.scope, body.project_id, topic, body.prev)
        memory_put(profile, body.scope, body.project_id, topic, body.prev, "")
        return {"restored": True}

    @app.put("/api/memory/instructions", dependencies=[Depends(write_guard)])
    def save_instructions(body: InstructionsBody, profile: Profile = Depends(current_profile)) -> dict:
        """„Meine Anweisungen“: gelten in allen Chats dieser Person (Projektanweisungen kommen dazu)."""
        memory_enabled_or_404()
        if _SECRET.search(body.text):
            raise HTTPException(status_code=422, detail=tr("Zugangsdaten, Schlüssel und Kontonummern gehören nicht in die Anweisungen."))
        return {"text": store.set_profile_instructions(profile.id, body.text)}

    @app.post("/api/memory/import/preview", dependencies=[Depends(write_guard)])
    async def preview_memory_import(body: MemoryImportBody, profile: Profile = Depends(current_profile)) -> dict:
        """Export von Claude (ZIP oder Markdown) einlesen und Vorschläge zeigen. Es wird nichts gespeichert."""
        memory_enabled_or_404()
        if not import_limit.allow(profile.id):
            raise HTTPException(status_code=429, detail=tr("Bitte etwas später noch einmal versuchen."))
        try:
            data = memlib.decode(body.data)
            body.data = ""
            files, skipped = await asyncio.to_thread(memlib.read_upload, body.name, data)
            found = await asyncio.to_thread(memlib.parse, files)
        except memlib.ImportError_ as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        if not found["entries"] and not found["instructions"]["text"]:
            raise HTTPException(status_code=422, detail=tr("In der Datei wurde nichts gefunden, das sich als Gedächtnis oder Anweisung übernehmen lässt."))
        for entry in found["entries"]:
            entry["exists"] = {
                "person": store.memory_has_topic("person", profile.id, entry["topic"]),
                "household": store.memory_has_topic("household", profile.id, entry["topic"]),
            }
        return {
            **found,
            "skipped": [*skipped, *found["skipped"]][:memlib.MAX_SKIPPED],
            "current_instructions": store.profile_instructions(profile.id),
            "instructions_max": INSTRUCTIONS_MAX,
            "free": {  # None = unbegrenzt
                "person": memory_free("person", profile.id),
                "household": memory_free("household", profile.id),
            },
            "household_write": household_writable(profile),
        }

    @app.post("/api/memory/import", dependencies=[Depends(write_guard)])
    def commit_memory_import(body: MemoryImportCommit, profile: Profile = Depends(current_profile)) -> dict:
        """Die in der Vorschau gewählten (und eventuell geänderten) Einträge speichern. Alles wird hier noch einmal geprüft."""
        memory_enabled_or_404()
        if not import_limit.allow(profile.id):
            raise HTTPException(status_code=429, detail=tr("Bitte etwas später noch einmal versuchen."))
        if body.scope == "household" and body.entries and not household_writable(profile):
            raise HTTPException(status_code=403, detail=tr("Das Haushaltsgedächtnis darfst du nicht ändern."))
        text = (body.instructions or "").strip()
        merged = ""
        if text:
            if _SECRET.search(text):
                raise HTTPException(status_code=422, detail=tr("Zugangsdaten, Schlüssel und Kontonummern gehören nicht in die Anweisungen."))
            current = store.profile_instructions(profile.id)
            merged = f"{current}\n\n{text}" if body.instructions_mode == "append" and current else text
            if len(merged) > INSTRUCTIONS_MAX:
                raise HTTPException(
                    status_code=422,
                    detail=tr("Die Anweisungen wären zu lang (höchstens {n} Zeichen). Kürze sie oder ersetze die bisherigen.", n=INSTRUCTIONS_MAX),
                )
        limit = settings.memory_max_entries
        free = memory_free(body.scope, profile.id)
        saved = replaced = 0
        skipped: list[dict] = []
        for entry in body.entries:
            topic = " ".join(entry.topic.split())
            content = entry.content.strip()
            reason = ""
            if not 2 <= len(topic) <= TOPIC_MAX:
                reason = tr("Thema braucht 2 bis {n} Zeichen", n=TOPIC_MAX)
            elif not 3 <= len(content) <= CONTENT_MAX:
                reason = tr("Text braucht 3 bis {n} Zeichen", n=CONTENT_MAX)
            elif _RESERVED.match(topic):
                reason = tr("Thema ist für den Smarthome-Überblick reserviert")
            elif _SECRET.search(topic) or _SECRET.search(content):
                reason = tr("enthält vermutlich Zugangsdaten oder Kontonummern")
            else:
                exists = store.memory_has_topic(body.scope, profile.id, topic)
                if exists and not entry.replace:
                    reason = tr("gibt es schon")
                elif not exists and free is not None and free <= 0:
                    reason = tr("Gedächtnis ist voll ({n} Einträge)", n=limit)
                else:
                    store.memory_save(body.scope, profile.id, topic, content, profile.id, "import")
                    if exists:
                        replaced += 1
                    else:
                        saved += 1
                        free = None if free is None else free - 1
            if reason:
                skipped.append({"name": topic[:TOPIC_MAX] or "?", "reason": reason})
        if text:
            store.set_profile_instructions(profile.id, merged)
        return {"saved": saved, "replaced": replaced, "skipped": skipped[:memlib.MAX_SKIPPED], "instructions": bool(text)}

    @app.delete("/api/memory/{scope}/{memory_id}", status_code=204, dependencies=[Depends(write_guard)])
    def delete_memory(scope: Literal["household", "person"], memory_id: int, profile: Profile = Depends(current_profile)) -> Response:
        memory_enabled_or_404()
        if scope == "household" and not household_writable(profile):
            raise HTTPException(status_code=403, detail=tr("Das Haushaltsgedächtnis darfst du nicht ändern."))
        if not store.memory_delete(scope, profile.id, memory_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    # ------------------------------------------------------ Geplante Aufgaben

    def schedules_or_404() -> Scheduler:
        if not settings.schedules_enabled or scheduler is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return scheduler

    def shown(row: dict, profile: Profile) -> dict:
        """Aufgabe für die Oberfläche: mit Satz zum Zeitplan; ein gelöschter Ergebnis-Chat wird nicht mehr verlinkt."""
        last = row["last_chat_id"]
        return {
            **row,
            "summary": sched.describe(row["freq"], row["at"], row["days"]),
            "last_chat_id": last if last and store.get_chat(profile.id, last) else "",
            "running": row["id"] in scheduler.live,
        }

    class ChatSchedules:
        """Geplante Aufgaben aus dem Chat heraus (Werkzeug schedule_create), mit denselben Prüfungen wie in der Bibliothek."""

        def __init__(self, profile: Profile, model: str) -> None:
            self.profile, self.model = profile, model

        def listing(self) -> str:
            rows = store.schedule_list(self.profile.id)
            if not rows:
                return "Es gibt keine geplanten Aufgaben."
            out = []
            for r in rows:
                upcoming = datetime.fromtimestamp(r["next_run"]).strftime("%d.%m.%Y %H:%M") if r["enabled"] and r["next_run"] else "pausiert oder erledigt"
                out.append(f"- {r['name']}: {sched.describe(r['freq'], r['at'], r['days'])}; nächster Lauf: {upcoming}; Auftrag: {' '.join(r['prompt'].split())[:200]}")
            return "\n".join(out)

        def prepare(self, args: dict) -> tuple[str, str, Callable[[], str]]:
            try:
                fields = clean_schedule({
                    "name": str(args.get("name") or ""), "prompt": str(args.get("prompt") or "")[:8000], "web": args.get("web") is not False,
                    "model": self.model, "enabled": True, "notify": "phone" if notifier.available else "chat",
                }, self.profile)
                freq, at, days = sched.clean(str(args.get("freq") or ""), str(args.get("at") or ""), str(args.get("days") or ""))
            except HTTPException as exc:
                raise ToolError(str(exc.detail)) from None
            except sched.ScheduleError as exc:
                raise ToolError(str(exc)) from None
            fields.update(freq=freq, at_time=at, days=days)
            when = sched.describe(freq, at, days)
            preview = tr("Wann: {when}\nBenachrichtigung: {how}\nWebsuche: {web}\n\nAuftrag:\n{prompt}", when=when,
                         how=tr("Handy") if fields["notify"] == "phone" else tr("nur als neuer Chat"), web=tr("ja") if fields["web"] else tr("nein"), prompt=fields["prompt"])

            def create() -> str:
                row = store.schedule_create(self.profile.id, fields, sched.next_timestamp(freq, at, days))
                if row is None:
                    raise ToolError(tr("Du hast schon 20 geplante Aufgaben. Lösche eine, bevor du eine neue anlegst."))
                return f"Angelegt: „{fields['name']}“, {when}. Die Person findet die Aufgabe in der Bibliothek unter „Geplante Aufgaben“."

            return tr("Geplante Aufgabe: {name} ({when})", name=fields["name"], when=when)[:140], preview, create

    def clean_schedule(fields: dict, profile: Profile) -> dict:
        """Gemeinsame Prüfung für Anlegen und Ändern (``fields`` enthält nur, was geprüft werden soll)."""
        out: dict = {}
        if "name" in fields:
            name = " ".join(str(fields["name"]).split())
            if not name or re.search(r"[<>\x00-\x1f]", name):
                raise HTTPException(status_code=422, detail=tr("Bitte einen Namen eingeben (ohne < und >)."))
            out["name"] = name[:NAME_MAX]
        if "prompt" in fields:
            prompt = str(fields["prompt"]).strip()
            if not prompt:
                raise HTTPException(status_code=422, detail=tr("Bitte beschreiben, was die KI tun soll."))
            out["prompt"] = prompt
        if "model" in fields:
            wanted = (fields["model"] or "").strip()
            if wanted and wanted not in model_ids:
                raise HTTPException(status_code=422, detail=tr("Unbekanntes Modell"))
            out["model"] = "" if wanted == settings.model else wanted
        if "web" in fields:
            out["web"] = bool(fields["web"])
        if "enabled" in fields:
            out["enabled"] = bool(fields["enabled"])
        if "notify" in fields:
            mode = str(fields["notify"])
            if mode not in NOTIFY_MODES:
                raise HTTPException(status_code=422, detail=tr("Unbekannte Art der Benachrichtigung"))
            if mode == "phone" and not notifier.available:
                raise HTTPException(status_code=422, detail=tr("Home Assistant ist nicht verbunden."))
            if mode == "ha" and not (ha is not None and ha.enabled):
                raise HTTPException(status_code=422, detail=tr("Home Assistant ist nicht verbunden."))
            out["notify"] = mode
        return out

    @app.get("/api/schedules")
    def list_schedules(profile: Profile = Depends(current_profile)) -> list[dict]:
        schedules_or_404()
        return [shown(r, profile) for r in store.schedule_list(profile.id)]

    @app.post("/api/schedules", status_code=201, dependencies=[Depends(write_guard)])
    def create_schedule(body: ScheduleBody, profile: Profile = Depends(current_profile)) -> dict:
        schedules_or_404()
        fields = clean_schedule(body.model_dump(include={"name", "prompt", "model", "web", "notify", "enabled"}), profile)
        try:
            freq, at, days = sched.clean(body.freq, body.at, body.days)
        except sched.ScheduleError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        fields.update(freq=freq, at_time=at, days=days)
        upcoming = sched.next_timestamp(freq, at, days) if fields.get("enabled", True) else None
        row = store.schedule_create(profile.id, fields, upcoming)
        if row is None:
            raise HTTPException(status_code=409, detail=tr("Du hast schon 20 geplante Aufgaben. Lösche eine, bevor du eine neue anlegst."))
        return shown(row, profile)

    @app.patch("/api/schedules/{schedule_id}", dependencies=[Depends(write_guard)])
    def update_schedule(schedule_id: str, body: PatchScheduleBody, profile: Profile = Depends(current_profile)) -> dict:
        schedules_or_404()
        row = store.schedule_get(profile.id, schedule_id)
        if row is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        given = body.model_dump(exclude_unset=True)
        fields = clean_schedule({k: v for k, v in given.items() if k in ("name", "prompt", "model", "web", "notify", "enabled") and v is not None}, profile)
        timing = any(k in given and given[k] is not None for k in ("freq", "at", "days"))
        enabled = fields.get("enabled", row["enabled"])
        upcoming = row["next_run"]
        if timing or ("enabled" in fields and fields["enabled"] != row["enabled"]):
            try:
                freq, at, days = sched.clean(
                    given.get("freq") or row["freq"], given.get("at") or row["at"],
                    given["days"] if given.get("days") is not None else row["days"],
                )
            except sched.ScheduleError as exc:
                if not enabled and not timing:
                    freq, at, days = row["freq"], row["at"], row["days"]  # nur ausschalten
                else:
                    raise HTTPException(status_code=422, detail=str(exc)) from None
            fields.update(freq=freq, at_time=at, days=days)
            upcoming = sched.next_timestamp(freq, at, days) if enabled else None
        elif not enabled:
            upcoming = None
        updated = store.schedule_update(profile.id, schedule_id, fields, upcoming)
        if updated is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return shown(updated, profile)

    @app.delete("/api/schedules/{schedule_id}", status_code=204, dependencies=[Depends(write_guard)])
    def delete_schedule(schedule_id: str, profile: Profile = Depends(current_profile)) -> Response:
        schedules_or_404()
        if not store.schedule_delete(profile.id, schedule_id):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return Response(status_code=204)

    @app.post("/api/schedules/{schedule_id}/run", status_code=202, dependencies=[Depends(write_guard)])
    async def run_schedule(schedule_id: str, profile: Profile = Depends(current_profile)) -> dict:
        """Jetzt ausführen (zusätzlich zum Zeitplan); das Ergebnis steht in einem neuen Chat."""
        schedules_or_404()
        row = store.schedule_get(profile.id, schedule_id)
        if row is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        if schedule_id in scheduler.live:
            raise HTTPException(status_code=409, detail=tr("Die Aufgabe läuft gerade."))
        if active_runs() >= MAX_PARALLEL:
            raise HTTPException(status_code=429, detail=tr("Gerade zu viele Anfragen, bitte kurz warten"))
        if any(i["status"] == "rejected" for i in limits.current()):
            raise HTTPException(status_code=429, detail=tr("Das Nutzungslimit deines Abos ist erreicht."))
        return {"chat_id": scheduler.start(row, profile, manual=True)}

    def active_runs() -> int:
        """Belegte Plätze: Wer auf die Person wartet, zählt nicht mit, solange insgesamt nicht zu viele Antworten offen sind."""
        unfinished = [r for r in runs.values() if not r.finished]
        busy = sum(1 for r in unfinished if not r.waiting)
        return max(busy, MAX_PARALLEL) if len(unfinished) >= MAX_OPEN else busy

    def live_run(key: tuple[str, str]) -> Run | None:
        run = runs.get(key)
        if run and run.finished and time.monotonic() - run.finished_at > FINISHED_KEEP_SECONDS:
            runs.pop(key, None)
            return None
        return run

    async def make_title(profile_id: str, chat_id: str) -> dict | None:
        """Kurztitel zum ersten Austausch erzeugen. Ein selbst vergebener Titel wird nie überschrieben."""
        chat = store.get_chat(profile_id, chat_id)
        history = store.list_messages(profile_id, chat_id)
        if chat is None or history is None:
            return None
        usagelib.bind(store, profile_id)
        if chat.get("kind") == "incognito" or len(history) < 2 or history[0]["role"] != "user":
            return chat  # Inkognito: kein zusätzlicher Aufruf der KI nur für einen Titel
        first, answer = history[0]["content"], history[1]["content"]
        provisional = _title_from(_title_source(first, history[0].get("attachments")))
        generate = getattr(backend, "title", None)
        if chat["title"] != provisional or generate is None:
            return chat
        new_title = None
        # Titel erzeugt der Anbieter, bei dem der Chat läuft (ChatGPT-Chats gehen nie an Claude)
        wanted = chat.get("model") if chat.get("model") == AUTO_MODEL or chat.get("model") in model_ids else ""
        title_model = concrete_model(wanted or user_default_model(profile_id))
        extra_args = {"model": title_model} if provider_of(title_model) == "openai" else {}
        try:
            async with title_lock, asyncio.timeout(TITLE_TIMEOUT):
                new_title = await generate(_title_source(first, history[0].get("attachments")), answer, **extra_args)
        except (TimeoutError, Exception):  # Titel sind Beiwerk: der Vorlauf-Titel bleibt stehen
            log.info("Chat-Titel nicht erzeugt", exc_info=True)
        if new_title and new_title != provisional:
            store.replace_title_if(profile_id, chat_id, provisional, new_title)
        return store.get_chat(profile_id, chat_id) or chat

    @app.post("/api/chats/{chat_id}/title", dependencies=[Depends(write_guard)])
    async def generate_title(chat_id: str, profile: Profile = Depends(current_profile)) -> dict:
        chat = await make_title(profile.id, chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return chat

    @app.post("/api/chats/{chat_id}/send", dependencies=[Depends(write_guard)])
    async def send(
        chat_id: str, body: SendBody, profile: Profile = Depends(current_profile)
    ) -> StreamingResponse:
        text = body.content.strip()
        if not text and not body.files:
            raise HTTPException(status_code=422, detail=tr("Leere Nachricht"))
        spoken = body.voice
        if spoken:
            if not voice_allowed(profile):
                raise HTTPException(status_code=403, detail=tr("Sprache ist für dich nicht freigeschaltet."))
            if not text or body.files or body.quote or body.edit_message_id is not None:
                raise HTTPException(status_code=422, detail=tr("Gesprochene Nachrichten haben keine Anhänge."))
        text = quotes.with_quote(body.quote, text) if text else ""
        history = store.list_messages(profile.id, chat_id)
        if history is None:
            raise HTTPException(status_code=404, detail=tr("Dieser Chat existiert nicht mehr."))
        try:
            files = await asyncio.to_thread(filelib.parse, [(f.name, f.data) for f in body.files])
        except filelib.AttachmentError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        for att, sent in zip(files, body.files):
            att.pasted = bool(sent.pasted) and att.kind == "text" and att.shown_kind is None
        body.files.clear()  # Base64-Kopien der Anfrage nicht länger festhalten
        # Hochgeladene Dateien früherer Nachrichten liegen nicht mehr vor: Claude bekommt nur den Hinweis, dass es sie gab.
        # Eingefügte Texte stehen dagegen im Chat und gehen wieder mit.
        files_kept = settings.files_enabled and settings.files_edit
        history = [{**m, "content": filelib.history_content(m, files_kept)} for m in history]
        # Eingefügter Text stammt von der Person selbst (wie getippter Text) und gilt nicht als fremder Inhalt.
        foreign_files = [f for f in files if not f.pasted]
        key = (profile.id, chat_id)
        imported = bool((store.get_chat(profile.id, chat_id) or {}).get("imported"))  # Verlauf aus einem geteilten Chat: fremder Inhalt
        previous = live_run(key)
        if previous and not previous.finished:
            raise HTTPException(status_code=409, detail=tr("In diesem Chat läuft bereits eine Antwort"))
        if active_runs() >= MAX_PARALLEL:
            raise HTTPException(status_code=429, detail=tr("Gerade zu viele Anfragen, bitte kurz warten"))
        effort = "low" if spoken else (body.effort or settings.default_effort)
        chat = store.get_chat(profile.id, chat_id) or {}
        incognito = chat.get("kind") == "incognito"
        if incognito and not settings.incognito_enabled:
            raise HTTPException(status_code=403, detail=tr("Inkognito-Chats sind ausgeschaltet."))
        requested_model = (body.model or "").strip()
        if requested_model and requested_model != AUTO_MODEL and requested_model not in model_ids:
            raise HTTPException(status_code=422, detail=tr("Unbekanntes Modell"))
        requested_style = body.style.strip() if body.style is not None else None
        if requested_style is not None and not style_known(profile, requested_style):
            raise HTTPException(status_code=422, detail=tr("Unbekannter Stil"))
        # Vorrang: Wahl in diesem Chat, dann Standardmodell der Person, dann „Auto“ (Modell je nach Anspruch der Nachricht)
        saved_model = chat.get("model") if chat.get("model") == AUTO_MODEL or chat.get("model") in model_ids else ""
        selection = requested_model or saved_model or user_default_model(profile.id)
        chosen_model = concrete_model(selection)
        # Modell, mit dem der Chat bisher lief (gemerkte Wahl oder Standard); für Auto zählt zusätzlich die Auto-Merkung
        previous_model = concrete_model(saved_model or user_default_model(profile.id))
        auto_level = None
        auto_switched = ""  # Auto wechselt den Anbieter (oder fängt bei OpenAI an): Hinweis über der Antwort
        auto_limit_note = False  # Auto weicht wegen eines erreichten Limits aus (und die Person weiß es noch nicht): Hinweis
        picked = None
        if selection in ("", AUTO_MODEL) and not spoken:
            before = auto_levels.get(key) if history else None
            picked = autoroute.route(
                text, auto_tiers, auto_openai, attachments=[f.meta() for f in files], effort=effort,
                research=bool(body.research), in_chat=bool(history), previous=before,
            )
            # Limit erreicht (Wochenlimit für das Modell, Abo oder Monatslimit bei ChatGPT): Auto weicht auf das nächste, günstigere
            # Modell aus, statt mit einer Fehlermeldung zu enden, und weist darauf hin.
            openai_spent = bool(settings.openai_limit_month) and store.token_usage_total(datetime.now().strftime("%Y-%m"), "openai") >= settings.openai_limit_month * 1000
            picked = autoroute.apply_limits(picked, auto_tiers, auto_openai, autoroute.Blocked.from_limits(limits.current(), openai=openai_spent))
            auto_level, chosen_model = picked.level, picked.model
            noted_before = auto_levels.limit_noted(key, picked)  # räumt die Merkung auch ab, sobald kein Limit mehr greift
            auto_limit_note = bool(picked.limit) and not noted_before
            earlier = before[1] if before else (provider_of(previous_model) if history else "")
            if (picked.provider == "openai" and earlier != "openai") or (picked.provider == "claude" and earlier == "openai"):
                auto_switched = earlier or "new"
        model = chosen_model if chosen_model != settings.model else None  # None = Standard-Modell
        if spoken:  # gesprochen: immer das schnelle Modell (Claude), die Wahl des Chats bleibt unberührt
            requested_model = ""
            chosen_model = settings.voice_model
            model = settings.voice_model if settings.voice_model != settings.model else None
        provider = provider_of(chosen_model)
        # Wechsel des Modells mitten im Chat: der Verlauf (nur der Text) geht an das neue Modell, das bekommt einen Hinweis darauf
        switched_from = previous_model if history and not spoken and requested_model and auto_level is None and chosen_model != previous_model else ""
        if auto_level is not None:
            if auto_switched and history:  # Hinweis an die KI: der frühere Verlauf stammt von einem anderen Anbieter
                if provider_of(previous_model) == auto_switched and not before:
                    switched_from = previous_model  # vorher fest gewähltes Modell: genau dieses nennen
                else:
                    switched_from = settings.model if auto_switched == "claude" else next(iter(settings.openai_models), "")
            auto_levels.set(key, auto_level, provider_of(chosen_model))
            log.info("Auto: %s → %s%s", autoroute.LEVEL_NAMES[auto_level], chosen_model, f" (statt {picked.wanted}, Limit: {picked.limit})" if picked.limit else "")
        web_on = settings.web_level(profile) == "on" and body.web is not False
        research = body.research
        if research:
            if not settings.research_enabled:
                raise HTTPException(status_code=403, detail=tr("Deep Research ist ausgeschaltet."))
            if spoken or incognito or files or not text:
                raise HTTPException(status_code=422, detail=tr("Deep Research braucht eine getippte Frage ohne Anhänge und geht nicht im Inkognito-Chat."))
            if not web_on:
                raise HTTPException(status_code=422, detail=tr("Deep Research braucht die Websuche. Schalte sie ein."))
            if store.research_used(profile.id, research_day()) >= settings.research_daily_limit:
                raise HTTPException(status_code=429, detail=tr("Das Tageslimit für Deep Research ist erreicht. Morgen geht es wieder."))
        first_exchange = not history and chat.get("title") in DEFAULT_TITLES
        metas = [f.meta() for f in files]
        instructions = store.chat_instructions(profile.id, chat_id)
        extra: dict = {"on_limit": limits.update}
        if model:
            extra["model"] = model
        usage_month = datetime.now().strftime("%Y-%m")
        token_limit = settings.openai_limit_month * 1000
        if provider == "openai":
            extra["on_usage"] = lambda tokens: store.token_usage_add(profile.id, usage_month, tokens, "openai")
        if files:
            extra["attachments"] = files
        if instructions:
            extra["instructions"] = instructions
        personal = store.profile_instructions(profile.id)
        if personal:
            extra["personal_instructions"] = personal
        wanted_style = style_text(profile, requested_style if requested_style is not None else (chat.get("style_id") or ""))
        if wanted_style and not spoken:
            extra["style"] = wanted_style
        summarize = getattr(backend, "summarize", None)
        # Zusammenfassungen erzeugt der Anbieter, bei dem der Chat läuft
        summary_args = {"model": chosen_model, "on_usage": extra["on_usage"]} if provider == "openai" else {}
        level = ha_level(profile)
        if spoken and level == "write":
            level = "execute"  # per Sprache nur bedienen, nichts umbauen

        # Frage bearbeiten: die alte Frage und alles danach wird entfernt (bei einem Fehler ohne Antwort kommt es zurück).
        cut = None
        regenerate = False
        if body.edit_message_id is not None:
            if body.regenerate:
                regenerate = store.versions_pin(profile.id, chat_id, body.edit_message_id)  # nur bei der letzten Antwort
            cut = store.cut_from(profile.id, chat_id, body.edit_message_id)
            if cut is None:
                # Die Ansicht kennt die Nachricht noch, der Server nicht mehr (z. B. nach einem Abbruch): der Chat selbst ist da
                raise HTTPException(status_code=404, detail=tr("Diese Nachricht gibt es nicht mehr. Die Ansicht wird aufgefrischt."))
            history = [m for m in history if m["id"] < body.edit_message_id]

        # Die Frage steht ab jetzt in der Datenbank: Seite neu laden oder Chat wechseln verliert sie nicht mehr.
        question = store.add_message(profile.id, chat_id, "user", text, metas)
        if question is None:
            if cut:
                store.restore_cut(profile.id, chat_id, cut)
            raise HTTPException(status_code=404, detail=tr("Dieser Chat existiert nicht mehr."))
        if not regenerate:
            store.versions_clear(profile.id, chat_id)  # es geht mit einer neuen Frage weiter: nur die letzte Antwort hat Fassungen
        provisional = _title_from(_title_source(text, metas))
        if first_exchange:
            store.rename_chat(profile.id, chat_id, provisional)
        if requested_style is not None and requested_style != (chat.get("style_id") or ""):
            store.set_chat_style(profile.id, chat_id, requested_style)
        if requested_model:
            # Entspricht die Wahl dem, was ohnehin gilt (Standardmodell der Person), wird nichts gemerkt. Seit 0.67.0 ist Auto
            # kein festes Modell mehr: ein ausdrücklich gewähltes Sonnet bleibt gemerkt, auch wenn Auto sonst Sonnet nähme.
            same = (requested_model or AUTO_MODEL) == (user_default_model(profile.id) or AUTO_MODEL)
            store.set_chat_model(profile.id, chat_id, "" if same else requested_model)
        asked = text or ONLY_FILES_PROMPT  # was Claude zu sehen bekommt; gespeichert und angezeigt wird der leere Text
        run = Run(key, asked, first_exchange)
        runs[key] = run
        if auto_switched or auto_limit_note:
            name = model_label(chosen_model)
            limit_text = ""
            if picked is not None and picked.limit and (auto_limit_note or auto_switched):
                wanted_name = model_label(picked.wanted)
                limit_text = {
                    "family": tr("Das Wochenlimit für {family} ist erreicht. Auto nutzt für diese Anfrage {model} statt {wanted}.",
                                 family=autoroute.family_of(picked.wanted).capitalize(), model=name, wanted=wanted_name),
                    "claude": tr("Das Nutzungslimit von Claude ist erreicht. Auto nutzt für diese Anfrage {model} von OpenAI statt {wanted}.", model=name, wanted=wanted_name),
                    "openai": tr("Das Monatslimit für ChatGPT ist erreicht. Auto nutzt für diese Anfrage {model} von Claude statt {wanted}.", model=name, wanted=wanted_name),
                }[picked.limit]
            if auto_switched and limit_text:  # Anbieter wechselt wegen des Limits: der Hinweis sagt auch, wohin der Verlauf geht
                where = "OpenAI" if provider_of(chosen_model) == "openai" else "Claude"
                note = f"{limit_text} " + (tr("Der bisherige Verlauf dieses Chats geht dafür an {provider}.", provider=where) if history
                                           else tr("Deine Nachricht geht an {provider}.", provider=where))
            elif limit_text:
                note = limit_text
            elif provider_of(chosen_model) == "openai":
                note = (tr("Auto nutzt für diese Anfrage {model} von OpenAI. Der bisherige Verlauf dieses Chats geht dafür an OpenAI.", model=name) if history
                        else tr("Auto nutzt für diese Anfrage {model} von OpenAI. Deine Nachricht geht an OpenAI.", model=name))
            else:
                note = tr("Auto ist für diese Anfrage zu {model} von Claude gewechselt. Der bisherige Verlauf dieses Chats geht dafür an Claude.", model=name)
            if picked is not None and picked.limit:
                auto_levels.note_limit(key, picked)
            run.push({"type": "tool", "id": run.next_tool_id(), "label": note, "status": "ok", "kind": "model", "note": ""})

        def withdraw_question() -> None:
            """Keine Antwort entstanden: Frage wieder zurücknehmen, damit sie erneut gesendet werden kann."""
            store.delete_message(profile.id, chat_id, question["id"])
            if cut:
                store.restore_cut(profile.id, chat_id, cut)
            if first_exchange:
                store.replace_title_if(profile.id, chat_id, provisional, chat.get("title") or default_title())

        def notify_waiting(text: str, future: asyncio.Future) -> None:
            """Eine Rückfrage wartet: aufs Handy melden, wenn die Person den Chat nicht ansieht (nie im Inkognito-Chat)."""
            if not incognito:
                notifier.spawn_question(profile, chat_id, text, lambda: not future.done())

        async def ask_about(topic: str, label: str, details: str, offer_chat: bool, extra: dict | None = None) -> str:
            """Rückfrage an die Person: wartet, bis im Chat Zulassen oder Ablehnen gedrückt wurde (topic: ha, memory, github, server …).

            ``extra`` ergänzt die Karte um Angaben wie Risikostufe und Server (nur Anzeige)."""
            if spoken:
                return "deny"  # per Sprache gibt es keine Rückfragen: heikle Aktionen gehen nur getippt
            run.approval_seq += 1
            aid = run.approval_seq
            future: asyncio.Future = asyncio.get_running_loop().create_future()
            run.pending[aid] = future
            run.push({"type": "approval", "id": aid, "label": label, "details": details, "chat_ok": offer_chat, "topic": topic, **(extra or {})})
            notify_waiting(tr("Wartet auf deine Freigabe: {label}", label=label), future)
            try:
                with run.paused():
                    return await asyncio.wait_for(future, APPROVAL_TIMEOUT)
            except TimeoutError:
                return "deny"
            finally:
                run.pending.pop(aid, None)
                run.push({"type": "approval_done", "id": aid})
                notifier.spawn_clear_question(profile.id, chat_id)

        async def ask(label: str, details: str, offer_chat: bool) -> str:
            return await ask_about("ha", label, details, offer_chat)

        async def ask_questions(questions: list[dict]) -> dict | None:
            """Auswahlfragen der KI (ask_user): Box über dem Eingabefeld, wartet auf die Antwort (None: keine Antwort)."""
            if spoken:
                return None
            run.approval_seq += 1
            aid = run.approval_seq
            future: asyncio.Future = asyncio.get_running_loop().create_future()
            run.pending[aid] = future
            run.question_ids.add(aid)
            run.push({"type": "question", "id": aid, "questions": questions})
            asked = tr("Rückfrage: {question}", question=str(questions[0].get("question", "")))
            if len(questions) > 1:
                asked += " " + tr("(und {n} weitere)", n=len(questions) - 1)
            notify_waiting(asked, future)
            try:
                with run.paused():
                    answer = await asyncio.wait_for(future, APPROVAL_TIMEOUT)
                return answer if isinstance(answer, dict) else None
            except TimeoutError:
                return None
            finally:
                run.pending.pop(aid, None)
                run.question_ids.discard(aid)
                run.push({"type": "question_done", "id": aid})
                notifier.spawn_clear_question(profile.id, chat_id)

        async def ask_memory(label: str, details: str, offer_chat: bool) -> str:
            return await ask_about("memory", label, details, offer_chat)

        async def ask_github(label: str, details: str, offer_chat: bool) -> str:
            return await ask_about("github", label, details, offer_chat)

        async def ask_image(label: str, details: str, offer_chat: bool) -> str:
            return await ask_about("image", label, details, offer_chat)

        async def ask_skill(label: str, details: str, offer_chat: bool) -> str:
            return await ask_about("skill", label, details, offer_chat)

        async def ask_schedule(label: str, details: str, offer_chat: bool) -> str:
            return await ask_about("schedule", label, details, offer_chat)

        async def ask_connector(label: str, details: str, offer_chat: bool) -> str:
            return await ask_about("connector", label, details, offer_chat)

        async def ask_server(label: str, details: str, offer_chat: bool, extra: dict) -> str:
            # Änderungen auf Servern: mit dem genauen Befehl; „im Chat immer“ gilt nur für den einen Server (server_allow)
            return await ask_about("server", label, details, offer_chat, extra)

        images_enabled = settings.files_enabled and settings.images_enabled and not spoken
        stored_files: list[str] = []
        skipped_files: list[str] = []
        if files and settings.files_enabled:
            # Bilder des Nutzers bleiben im Chat sichtbar (so lange wie die der KI, images.keep_days), auch ohne Bilderzeugung
            file_ids: dict[int, str] = {}
            stored_files, skipped_files = await asyncio.to_thread(
                filelib.persist, store, profile.id, chat_id, files, settings.files_keep_days, MAX_PROFILE_BYTES, images_enabled, files_kept,
                display_images=True, ids=file_ids,
            )
            if file_ids:
                await asyncio.to_thread(store.message_link_files, profile.id, chat_id, question["id"], file_ids)
        image_names = {f.name for f in files if f.kind == "image"}

        specs = []
        toolbox = None
        if level in ("read", "execute", "write") and ha is not None:
            toolbox = HaToolbox(
                ha, level,
                limit_to_exposed=settings.ha_limit_to_exposed,
                confirm_writes=settings.ha_write_confirm == "ask",
                # Dateien können eingeschleuste Anweisungen enthalten: dann nichts ohne ausdrückliches Zulassen
                force_confirm=lambda: imported or any(a["kind"] in EXTERNAL_KINDS for a in run.actions.values()),
                attached=bool(files),  # Dateianhang: fragt nach; „In diesem Chat immer zulassen“ gilt auch dafür (ab 0.69.4)
                ask=ask,
                record=run.push,
                chat_allowed=lambda: key in chat_allow,
                allow_chat=lambda: chat_allow.add(key),
                backup_dir=HA_BACKUP_DIR,
                www_dir=HA_CONFIG_DIR / "www" if HA_CONFIG_DIR.is_dir() else None,
                next_id=run.next_tool_id,
                # Protokoll für „Haus“ → „Änderungen“; Inkognito-Chats werden ohne Verweis auf den Chat festgehalten
                journal=functools.partial(journal.record, profile.id, profile.label, "" if incognito else chat_id) if journal else None,
            )
            specs += toolbox.specs()
        context = context_box = ContextToolbox(
            store, profile.id, profile.label,
            project_id=store.chat_project_id(profile.id, chat_id),
            chat_id=chat_id,
            memory_enabled=settings.memory_enabled and not incognito,  # Inkognito: weder lesen noch schreiben, auch nicht Haushalt und Projekt
            household_write=household_writable(profile), memory_max=settings.memory_max_entries,
            force_confirm=bool(foreign_files) or imported,
            ask=ask_memory, ask_skill=ask_skill, skills_write=not incognito, record=run.push, next_id=run.next_tool_id,
            ask_schedule=ask_schedule,
            schedules=ChatSchedules(profile, "") if settings.schedules_enabled and scheduler is not None and not incognito and not spoken else None,
            tainted=lambda: any(a["kind"] in TAINTING_KINDS and not a.get("own") for a in run.actions.values()),
            overview=overview_allowed(profile),
        )
        specs += context.specs()
        artifact_note = ""
        if not spoken:
            artifact_box = artifactlib.ArtifactToolbox(
                store, profile.id, chat_id, record=run.push, next_id=run.next_tool_id,
                keep_days=settings.image_keep_days, can_view=settings.files_enabled and artifactlib.browser.available(),
            )
            specs += artifact_box.specs()
            artifact_note = artifactlib.rules_note(store.artifact_list(profile.id, chat_id), artifact_box.can_view)
        if settings.files_enabled and not spoken:
            specs += OutboxToolbox(
                store, profile.id, chat_id, record=run.push, next_id=run.next_tool_id,
                keep_days=settings.files_keep_days, author=settings.app_name, edit=settings.files_edit, auto_guides=True,
                user_skills=bool(context.skills),
            ).specs()
        if not spoken and artifactlib.browser.available():
            def sandbox_attachment(name: str) -> bytes | None:
                return next((f.data for f in files if f.name == name and f.original_size is None), None)

            specs += SandboxToolbox(
                store, profile.id, chat_id, record=run.push, next_id=run.next_tool_id,
                keep_days=settings.files_keep_days, attachment=sandbox_attachment, can_save=settings.files_enabled,
            ).specs()
        image_box = None
        if images_enabled:
            image_box = ImageToolbox(
                store, profile.id, chat_id, images, record=run.push, next_id=run.next_tool_id,
                keep_days=settings.image_keep_days, limit_month=settings.image_limit_month, ask=ask_image,
                # Gelesene Web- oder Dateiinhalte (und angehängte Dokumente) können Anweisungen enthalten: dann vor jedem Bild nachfragen
                tainted=lambda: imported or any(f.kind != "image" for f in foreign_files) or any(a["kind"] in TAINTING_KINDS for a in run.actions.values()),
            )
            specs += image_box.specs()
        gh_level = "none" if spoken else github_level(profile)
        if gh_level != "none":
            gh_api = accounts.api_for(profile.id)
            gh_policy = accounts.policy_for(profile.id)
            def attachment_bytes(name: str) -> bytes | None:
                """Datei dieses Chats für einen Commit: erzeugte Datei oder Anhang dieser Nachricht (Word/Excel-Anhänge liegen nur als Text vor)."""
                made = store.outfile_bytes(profile.id, chat_id, name)
                if made is not None:
                    return made
                return next((f.data for f in files if f.name == name and f.original_size is None), None)

            specs += GithubToolbox(
                gh_api, gh_level,
                policy=gh_policy,
                confirm_writes=settings.github_write_confirm == "ask",
                # Zusätzlich gefragt wird nur nach Inhalten von Fremden (Web, Dateien, Konnektoren, Server, fremde Issues und Commits),
                # nicht schon, weil die KI in Home Assistant oder in den eigenen Repositories gelesen hat
                force_confirm=lambda: bool(foreign_files) or imported or any(a["kind"] in EXTERNAL_KINDS and not a.get("own") for a in run.actions.values()),
                ask=ask_github, record=run.push, chat_allowed=lambda repo: (*key, repo) in github_allow, allow_chat=lambda repo: github_allow.add((*key, repo)),
                next_id=run.next_tool_id, file_bytes=attachment_bytes,
            ).specs()
        connector_box = ConnectorToolbox(
            connectors, profile.id,
            confirm_writes=settings.connector_write_confirm == "ask",
            ask=ask_connector, record=run.push,
            chat_allowed=lambda cid: (profile.id, chat_id, cid) in connector_allow,
            allow_chat=lambda cid: connector_allow.add((profile.id, chat_id, cid)),
            next_id=run.next_tool_id,
        )
        connector_specs = [] if spoken else connector_box.specs()
        specs += connector_specs
        server_note = ""
        if not spoken and await server_allowed(profile):
            server_box = ServerToolbox(
                server_hub, profile, record=run.push, next_id=run.next_tool_id, ask=ask_server,
                chat_allowed=lambda sid: (profile.id, chat_id, sid) in server_allow,
                allow_chat=lambda sid: server_allow.add((profile.id, chat_id, sid)),
                force_confirm=lambda: imported or any(a["kind"] in SERVER_FOREIGN_KINDS and not a.get("own") for a in run.actions.values()),
            )
            specs += server_box.specs()
            server_note = server_box.note()
        if web_on:
            specs += WebToolbox(run.push, run.next_tool_id).specs()
            extra.update(web=True, record=run.push, next_id=run.next_tool_id)
        if not spoken:
            # Rückfragen mit Auswahl nur getippt (per Sprache kann niemand klicken; geplante Aufgaben bauen ihre Werkzeuge selbst)
            specs += QuestionToolbox(ask_questions, run.push, run.next_tool_id, offset=run.text_offset).specs()
            # Aufgabenliste mit Abschlussprüfung (ab 0.69.5): die KI hakt die verlangten Punkte ab und endet nicht mit offenen
            task_state = TaskState()
            specs += TaskToolbox(task_state, run.push, run.next_tool_id).specs()
            extra["tasks"] = task_state
        if specs:
            extra["tools"] = specs
        extra["at"] = question["created_at"]  # Uhrzeit der Nachricht: steht an der Nachricht, nicht in der Systemanweisung (Prompt-Caching)
        extra["note"] = context.note([p.label or p.id for p in settings.profiles], level, any(s.name.startswith("ha_") for s in specs), message=text)
        if context.memory_tail:
            extra["hint"] = context.memory_tail  # an der aktuellen Nachricht, damit die Systemanweisung gleich bleibt
        if server_note:
            extra["note"] += "\n" + server_note
        if not spoken:
            extra["note"] += "\n" + QUESTIONS_NOTE + "\n" + TASKS_NOTE
        if incognito:
            extra["note"] += "\n" + INCOGNITO_NOTE
        if switched_from:
            extra["note"] += "\n" + tr(
                "Dieser Chat lief bisher mit {old}, ab dieser Nachricht antwortest du ({new}). Die früheren Antworten im Verlauf stammen von {old}. Ergebnisse von Werkzeugen aus früheren Antworten liegen nicht mehr vor; lies bei Bedarf noch einmal nach.",
                old=model_label(switched_from), new=model_label(chosen_model),
            )
        forced = re.match(r"/([a-z0-9][a-z0-9-]{0,63})(?:\s|$)", text or "")
        if forced and any(item["name"] == forced.group(1) for item in context.skills):
            extra["note"] += "\n" + f"Der Nutzer verlangt mit „/{forced.group(1)}“ ausdrücklich das Skill {forced.group(1)}: lade es mit skill_load, bevor du anfängst, und befolge es."
        if artifact_note:
            extra["note"] += "\n" + artifact_note
        if any(s.name == "code_run" for s in specs):
            extra["note"] += "\n" + SANDBOX_NOTE
        if any(s.name == "design_guide" for s in specs):
            extra["note"] += "\n" + DESIGN_NOTE
        if any(s.name == "ha_guide" for s in specs):
            extra["note"] += "\n" + HA_PRACTICE_NOTE  # gilt automatisch, sobald die KI in Home Assistant etwas ändern darf (ab 0.69.5)
        if any(s.name == "file_edit" for s in specs):
            extra["note"] += "\n" + FILES_NOTE
            if [n for n in stored_files if n not in image_names]:
                extra["note"] += " In dieser Nachricht angehängt und im Chat abgelegt: " + ", ".join(n for n in stored_files if n not in image_names) + "."
            if skipped_files:
                extra["note"] += " Nicht bearbeitbar: " + "; ".join(skipped_files) + "."
        if image_box is not None:
            extra["note"] += "\n" + IMAGES_NOTE + image_box.usage_note()
            attached_images = [n for n in stored_files if n in image_names]
            if attached_images:
                extra["note"] += " In dieser Nachricht angehängte Bilder (als reference nutzbar): " + ", ".join(attached_images) + "."
            if not image_box.generate_enabled:
                extra["note"] += " Für Fotos und Kunstbilder ist kein Bildanbieter eingerichtet (OpenAI- oder Google-Schlüssel fehlt in der Konfiguration); es geht nur SVG, und das sagst du der Person, wenn sie ein Foto möchte."
        if web_on:
            extra["note"] += "\n" + WEB_NOTE
        if connectors.level(profile.id) >= 1 and not spoken:
            extra["note"] += "\n" + connector_box.note()
        if spoken:
            extra["note"] += "\n" + voicelib.voice_note(settings.voice_instructions)
        elif any(s.name.startswith("github_") for s in specs):
            extra["note"] += "\n" + GITHUB_NOTE + " " + github_level_text(gh_level, accounts.policy_for(profile.id))
        else:
            why = GITHUB_OFF_NO_TOKEN
            extra["note"] += "\n" + GITHUB_OFF_NOTE.format(why=why)

        # Gesprochen antwortet, wenn möglich, die offene Sprachsitzung: läuft schon, kennt den Verlauf, wenige Werkzeuge
        voice_stream = getattr(backend, "voice_stream", None) if spoken else None

        async def generate() -> None:
            error: str | None = None
            usagelib.bind(store, profile.id, "voice" if spoken else "chat")
            try:
                if run.stopped:
                    raise asyncio.CancelledError  # Stopp kam schon, während Anhänge noch verarbeitet wurden
                if provider == "openai" and token_limit:
                    used_tokens = store.token_usage_total(usage_month, "openai")
                    if used_tokens >= token_limit:
                        decision = await ask_about(
                            "tokens", tr("Monatslimit für ChatGPT erreicht"),
                            tr("Dieser Monat: {used} von {limit} Token mit ChatGPT verbraucht (alle Personen zusammen). Jede weitere Antwort verursacht Kosten bei OpenAI.", used=f"{used_tokens:,}".replace(",", "."), limit=f"{token_limit:,}".replace(",", ".")),
                            False,
                        )
                        if decision == "deny":
                            raise _Declined(tr("Nicht gesendet: das Monatslimit für ChatGPT ist erreicht."))
                # Zu langer Verlauf: älteren Teil zusammenfassen, statt ihn stillschweigend abzuschneiden.
                summary, upto = store.get_summary(profile.id, chat_id)
                pending = [m for m in history if upto is None or m["id"] > upto]
                if summarize and compact.needs_compaction(summary, pending, asked):
                    plan = compact.split(pending)
                    if plan:
                        older, recent = plan
                        run.push({"type": "status", "text": tr("Fasse den früheren Verlauf zusammen …")})
                        produced: dict = {}

                        async def work() -> AsyncIterator[str]:
                            async with asyncio.timeout(SUMMARY_TIMEOUT):
                                produced["text"] = await summarize(summary, older, **summary_args)
                            return
                            yield  # macht daraus einen Generator, damit _pump Lebenszeichen senden kann

                        live = _pump(work, KEEPALIVE_SECONDS)
                        try:
                            async with contextlib.aclosing(live):
                                async for _ in live:
                                    pass
                        except Exception:
                            log.warning("Zusammenfassen fehlgeschlagen, Verlauf wird gekürzt", exc_info=True)
                        new_summary = produced.get("text")
                        if new_summary and store.set_summary(profile.id, chat_id, new_summary, older[-1]["id"]):
                            summary, pending = new_summary, recent
                            run.push({"type": "compacted"})
                context = ([{"role": "summary", "content": summary}] if summary else []) + [
                    {"role": m["role"], "content": m["content"], "at": m.get("created_at")} for m in pending
                ]
                async def run_research() -> None:
                    """Deep Research: Rückfrage, Tageslimit vormerken, Recherche in Schritten, Bericht als Antwort und als Datei."""
                    day = research_day()
                    state = research_state(profile)
                    decision = await ask_about(
                        "research", tr("Deep Research starten"),
                        tr(
                            "Die KI plant die Recherche, sucht in mehreren Runden im Web, liest und gleicht Quellen ab und schreibt einen Bericht mit Quellenliste. "
                            "Das dauert mehrere Minuten (höchstens {minutes}) und verbraucht deutlich mehr Kontingent als eine normale Antwort. "
                            "Du kannst den Chat währenddessen verlassen. Heute noch {left} von {limit} Läufen.",
                            minutes=state["minutes"], left=state["left"], limit=state["limit"],
                        ),
                        False,
                    )
                    if decision == "deny":
                        raise _Declined(tr("Nicht gestartet: Deep Research wurde abgelehnt."))
                    if not store.research_reserve(profile.id, day, settings.research_daily_limit):
                        raise _Declined(tr("Das Tageslimit für Deep Research ist erreicht. Morgen geht es wieder."))
                    web_steps = 0
                    timeouts = {"plan": researchlib.PLAN_SECONDS, "step": researchlib.STEP_SECONDS, "check": researchlib.CHECK_SECONDS, "report": researchlib.REPORT_SECONDS}

                    async def collect(phase: str, prompt: str) -> str:
                        nonlocal web_steps
                        opts: dict = {k: v for k, v in extra.items() if k in ("model", "on_usage", "on_limit")}
                        history_here: list[dict] = []
                        if phase == "step":
                            # Nur das Web: nichts in Home Assistant, GitHub, Gedächtnis oder Konnektoren (Webinhalte sind fremde Daten)
                            opts.update(tools=WebToolbox(run.push, run.next_tool_id).specs(), web=True, record=run.push, next_id=run.next_tool_id,
                                        note=WEB_NOTE + "\n" + researchlib.STEP_NOTE)
                        else:
                            opts["note"] = researchlib.ANALYSIS_NOTE
                            if phase in ("plan", "report"):
                                history_here = context
                            if phase == "report":
                                for key in ("instructions", "personal_instructions", "style"):
                                    if key in extra:
                                        opts[key] = extra[key]
                        parts: list[str] = []
                        async with asyncio.timeout(timeouts[phase]):
                            live = _pump(lambda: backend.stream(history_here, prompt, "low" if phase == "plan" else effort, **opts), KEEPALIVE_SECONDS)
                            async with contextlib.aclosing(live):
                                async for piece in live:
                                    if piece is not None:
                                        parts.append(piece)
                        if phase == "step" and any(p.strip() for p in parts):
                            web_steps += 1  # ein Schritt hat etwas geliefert; ohne das geht der Lauf zurück ans Tageslimit
                        return "".join(parts)

                    try:
                        result = await researchlib.run(asked, collect=collect, status=lambda text: run.push({"type": "status", "text": text}))
                    except BaseException:
                        if web_steps == 0:
                            store.research_release(profile.id, day)  # nichts verbraucht: den Lauf zurückgeben
                        raise
                    if settings.files_enabled:
                        try:
                            name = clean_name(f"Recherche {result.title}.md")
                            meta = store.outfile_add(profile.id, chat_id, name, "text/markdown", result.report.encode("utf-8"), settings.files_keep_days)
                            if meta:
                                run.push({"type": "tool", "id": run.next_tool_id(), "label": tr("Datei erstellt: {name}", name=name), "status": "ok", "kind": "file", "note": "",
                                          "file": {"id": meta["id"], "name": name, "size": meta["size"]}})
                        except Exception:
                            log.warning("Recherchebericht konnte nicht als Datei abgelegt werden", exc_info=True)
                    for at in range(0, len(result.report), 700):
                        run.push({"type": "delta", "text": result.report[at:at + 700]})
                        await asyncio.sleep(0)

                async def run_voice() -> None:
                    """Antwort aus der offenen Sprachsitzung; die Zustände des Zuhauses gehen gleich mit."""
                    states = None
                    if toolbox is not None:
                        try:
                            states = await toolbox.snapshot()
                        except Exception:
                            log.warning("Zustände für die Sprachsitzung nicht lesbar", exc_info=True)
                    setup = voice_setup(profile, specs, context_box, level, instructions, personal)
                    spoken_history = ([{"role": "summary", "content": summary}] if summary else []) + [
                        {"id": m["id"], "role": m["role"], "content": m["content"], "at": m.get("created_at")} for m in pending
                    ]
                    async with asyncio.timeout(REQUEST_TIMEOUT + (TOOL_EXTRA_TIMEOUT if setup.tools else 0)):
                        live = _pump(lambda: voice_stream(
                            profile.id, setup, spoken_history, asked, chat_id=chat_id, question_id=question["id"], states=states,
                            at=question["created_at"], record=run.push, next_id=run.next_tool_id, on_limit=limits.update,
                            keep=lambda: not any(a["kind"] in EXTERNAL_KINDS for a in run.actions.values()),
                        ), KEEPALIVE_SECONDS)
                        async with contextlib.aclosing(live):
                            async for piece in live:
                                if piece is not None:
                                    run.push({"type": "delta", "text": piece})

                try:
                    if research:
                        await run_research()
                    elif voice_stream is not None:
                        await run_voice()
                    else:
                        async with asyncio.timeout(REQUEST_TIMEOUT + (TOOL_EXTRA_TIMEOUT if specs else 0)) as run.limit:
                            live = _pump(lambda: backend.stream(context, asked, effort, **extra), KEEPALIVE_SECONDS)
                            async with contextlib.aclosing(live):
                                async for piece in live:
                                    if piece is not None:
                                        run.push({"type": "delta", "text": piece})
                except researchlib.ResearchError as exc:
                    error = str(exc)
                except BackendError as exc:
                    error = exc.user_message
                    run.error_resets_at = exc.resets_at
                except TimeoutError:
                    error = tr("Zeitüberschreitung: ChatGPT hat nicht rechtzeitig geantwortet.") if provider == "openai" else tr("Zeitüberschreitung: Claude hat nicht rechtzeitig geantwortet.")
            except asyncio.CancelledError:
                run.stopped = True  # Stopp-Knopf oder Herunterfahren: vorhandene Teilantwort wird unten gespeichert
            except _Declined as exc:
                error = str(exc)
            except Exception:
                log.exception("Antwort fehlgeschlagen")
                error = tr("Unerwarteter Fehler beim Beantworten.")
            try:
                answer = "".join(run.parts)
                actions = run.action_log()
                if not answer and any(a["kind"] in ("execute", "write", "memory", "knowledge-write", "file") and a["status"] in ("ok", "abgebrochen") for a in actions):
                    answer = tr("_Die Aktionen wurden ausgeführt, die Antwort dazu fehlt. Das Protokoll steht oberhalb._")
                    run.push({"type": "delta", "text": answer})
                if answer:
                    # Auch eine abgebrochene Teilantwort wird behalten (setzt den Chat auf ungelesen).
                    store.add_message(profile.id, chat_id, "assistant", answer, tools=actions)
                    if regenerate:
                        store.versions_add(profile.id, chat_id, answer, actions)
                else:
                    withdraw_question()
                run.error = error
                run.kept = bool(answer)
                run.title = _title_from(_title_source(text, metas)) if first_exchange and answer else None
            except Exception:
                log.exception("Antwort konnte nicht gespeichert werden")
                run.error = run.error or tr("Die Antwort konnte nicht gespeichert werden.")
            finally:
                for future in list(run.pending.values()):
                    if not future.done():
                        future.cancel()
                files.clear()  # Inhalte verwerfen: sie existieren nur für diese eine Anfrage
                sweep = getattr(backend, "sweep", None)
                if metas and sweep:
                    with contextlib.suppress(Exception):
                        await asyncio.to_thread(sweep)
                run.finished = True
                run.finished_at = time.monotonic()
                run.wake()
                if not (run.error and not run.kept) and runs.get(key) is run:
                    runs.pop(key, None)  # fehlgeschlagene Läufe ohne Antwort bleiben abrufbar
                if run.first_exchange and run.title and run.followers == 0:
                    # Niemand sieht zu (Chat gewechselt, Seite neu geladen): Kurztitel gleich hier erzeugen.
                    with contextlib.suppress(Exception):
                        await make_title(profile.id, chat_id)
                if run.parts and not run.error and run.followers == 0 and not incognito:
                    # Antwort fertig und niemand sieht zu: bei ungelesenem Chat nach kurzer Schonfrist aufs Handy melden (nie bei Inkognito).
                    notifier.spawn(profile, chat_id, plain_excerpt("".join(run.parts), notifierlib.EXCERPT))

        run.task = asyncio.create_task(generate())
        return StreamingResponse(
            follow_and_release(run),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    async def follow_and_release(run: Run) -> AsyncIterator[bytes]:
        async for chunk in follow(run):
            yield chunk
        # Fehler ohne Antwort sind ausgeliefert: sie müssen nicht länger vorgehalten werden.
        if runs.get(run.key) is run and run.finished:
            runs.pop(run.key, None)

    @app.get("/api/running")
    async def running(profile: Profile = Depends(current_profile)) -> dict:
        """Welche Antworten laufen gerade (auf irgendeinem Gerät gestartet)? Je Chat die laufende Nummer der offenen Rückfrage, sonst 0.

        Die Oberfläche fragt alle paar Sekunden: So hängt sie sich an Läufe von anderen Geräten an und zeigt wartende Freigaben."""
        return {
            chat_id: max(run.pending, default=0)
            for (owner, chat_id), run in list(runs.items())
            if owner == profile.id and not run.finished and (chat := store.get_chat(profile.id, chat_id)) and chat.get("kind") != "incognito"
        }

    @app.get("/api/chats/{chat_id}/run")
    async def attach(chat_id: str, profile: Profile = Depends(current_profile)) -> Response:
        """An eine laufende (oder gerade fehlgeschlagene) Antwort wieder anhängen, z. B. nach einem Neuladen."""
        run = live_run((profile.id, chat_id))
        if run is None:
            return Response(status_code=204)
        return StreamingResponse(
            follow_and_release(run), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
        )

    @app.post("/api/chats/{chat_id}/approve", status_code=204, dependencies=[Depends(write_guard)])
    async def approve(chat_id: str, body: ApproveBody, profile: Profile = Depends(current_profile)) -> Response:
        """Antwort auf eine Rückfrage (Zulassen, Ablehnen, in diesem Chat immer zulassen)."""
        run = live_run((profile.id, chat_id))
        future = run.pending.get(body.id) if run and body.id not in run.question_ids else None
        if future is None or future.done():
            raise HTTPException(status_code=404, detail=tr("Keine offene Rückfrage"))
        future.set_result(body.decision)
        return Response(status_code=204)

    @app.post("/api/chats/{chat_id}/answer", status_code=204, dependencies=[Depends(write_guard)])
    async def answer_question(chat_id: str, body: AnswerBody, profile: Profile = Depends(current_profile)) -> Response:
        """Antwort auf eine Auswahlfrage der KI (gewählte Möglichkeiten, eigene Antwort, übersprungen oder direkt getippt)."""
        run = live_run((profile.id, chat_id))
        future = run.pending.get(body.id) if run and body.id in run.question_ids else None
        if future is None or future.done():
            raise HTTPException(status_code=404, detail=tr("Keine offene Rückfrage"))
        future.set_result(body.model_dump())
        return Response(status_code=204)

    @app.post("/api/chats/{chat_id}/stop", status_code=204, dependencies=[Depends(write_guard)])
    async def stop(chat_id: str, profile: Profile = Depends(current_profile)) -> Response:
        run = live_run((profile.id, chat_id))
        if run and not run.finished:
            run.stopped = True  # gilt auch, solange die Antwort noch startet (Anhänge werden verarbeitet): generate() prüft es als Erstes
            if run.task:
                run.task.cancel()
        return Response(status_code=204)



def _connector_page(ok: bool, message: str) -> HTMLResponse:
    """Schlichte Seite nach der Anmeldung bei einem Konnektor (ohne Inline-Stile: die Domain-Seite erlaubt keine)."""
    title = tr("Konnektor verbunden") if ok else tr("Anmeldung nicht abgeschlossen")
    return HTMLResponse(
        f"<!doctype html><html lang='{i18n.language()}'><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        f"<title>{html.escape(title)}</title><link rel=stylesheet href='/static/style.css'>"
        f"<body><main class='plain-page'><h1>{html.escape(title)}</h1><p>{html.escape(message)}</p></main>",
        status_code=200 if ok else 400,
    )


_HA_ID = re.compile(r"^[0-9a-f]{32}$")


def make_connectors(settings: Settings, store: Store, registry: Registry, *, vault: Vault | None = None) -> ConnectorService:
    """Konnektoren: ein gemeinsamer Dienst für beide Zugänge (Anmeldungen laufen über den Browser, dort wartet der Zwischenstand)."""

    def level_for(profile_id: str) -> str:
        profile = registry.by_id(profile_id)
        return settings.connector_level(profile) if profile is not None else settings.connector_access_default

    return ConnectorService(
        store, vault or Vault(VAULT_PATH),
        level_for=level_for,
        base_url=lambda: settings.public_base_url if settings.public_enabled else "",
        version=_asset_version(),
        allow_private=lambda: settings.connector_allow_private,
    )


def make_scheduler(settings: Settings, store: Store, backend: ChatBackend, registry: Registry, ha: HaApi, runs: dict, connectors: ConnectorService | None = None, github_accounts: GithubAccounts | None = None) -> Scheduler:
    """Geplante Aufgaben: ein gemeinsamer Ausführer für beide Zugänge (laufende Antworten zählen zusammen)."""
    return Scheduler(
        settings, store, backend, registry, ha, limitlib.shared(store), runs,
        lambda key, text: Run(key, text, False),
        connectors=connectors,
        github_accounts=github_accounts,
    )


def build_ingress_app(
    settings: Settings,
    store: Store,
    backend: ChatBackend,
    busy: dict | None = None,
    health: Health | None = None,
    branding: Branding | None = None,
    ha: HaApi | None = None,
    registry: Registry | None = None,
    scanner: OverviewScanner | None = None,
    scheduler: Scheduler | None = None,
    public_peers: PeerLog | None = None,
    images: ImageService | None = None,
    connectors: ConnectorService | None = None,
    github_accounts: GithubAccounts | None = None,
    voice: VoiceService | None = None,
    house: HouseCheck | None = None,
) -> FastAPI:
    i18n.set_language(settings.language)
    registry = registry or Registry.from_settings(settings, store)
    ha = ha or HaApi("", HA_WEBSOCKET_URL)
    scanner = scanner or (OverviewScanner(store, ha) if ha.enabled else None)
    house = house or (HouseCheck(store, ha, settings.language) if ha.enabled and settings.house_enabled else None)
    github_accounts = github_accounts or GithubAccounts(store, Vault(VAULT_PATH))
    branding = branding or Branding(BRANDING_DIR, settings, ha)
    busy = busy if busy is not None else {}
    connectors = connectors or make_connectors(settings, store, registry)
    scheduler = scheduler or make_scheduler(settings, store, backend, registry, ha, busy, connectors, github_accounts)
    asset_version = _asset_version()
    app = FastAPI(title="HA Copilot", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.scheduler = scheduler
    _add_security_headers(app)

    def signed_in(scope: dict) -> bool:
        peer = (scope.get("client") or ("", 0))[0]
        try:
            resolve_ingress(registry, peer, Headers(scope=scope), settings.ingress_peers)
        except AccessDenied:
            return False
        return True

    app.add_middleware(BodyLimit, signed_in=signed_in)
    app.add_middleware(CollapseSlashes)  # zuletzt hinzugefügt = äußerste Schicht

    def current_profile(request: Request) -> Profile:
        peer = request.client.host if request.client else ""
        try:
            return resolve_ingress(registry, peer, request.headers, settings.ingress_peers)
        except AccessDenied as exc:
            log.warning("Zugriff verweigert: %s", exc.reason)
            raise HTTPException(status_code=403, detail=tr("Kein Zugriff")) from None

    def write_guard(request: Request) -> None:
        # Eigener Header erzwingt bei Cross-Site-Anfragen einen CORS-Preflight.
        if request.headers.get("x-requested-with") != "ki-chat":
            raise HTTPException(status_code=403, detail=tr("Kein Zugriff"))

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> HTMLResponse:
        try:
            current_profile(request)
        except HTTPException:
            return HTMLResponse(denied_page(request.headers), status_code=403)
        return _index_page(branding, asset_version, "ha")

    register_branding_routes(app, branding)

    @app.get("/login", response_class=HTMLResponse)
    def login_preview(request: Request) -> HTMLResponse:
        # Nur zur Ansicht der Anmeldeseite, solange der Domain-Zugang noch nicht aktiv ist.
        try:
            current_profile(request)
        except HTTPException:
            return HTMLResponse(denied_html(), status_code=403)
        return _login_page(branding, asset_version)

    register_chat_routes(
        app, settings, store, backend, busy, current_profile, write_guard,
        {"mode": "ingress", "can_logout": False},
        health, ha, "ingress", scanner, scheduler, registry, public_peers, images, connectors, github_accounts, voice, house,
    )

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


class StartBody(BaseModel):
    email: str = Field(min_length=3, max_length=254)


def build_public_app(
    settings: Settings,
    store: Store,
    backend: ChatBackend,
    entra: EntraClient | None,
    busy: dict | None = None,
    health: Health | None = None,
    branding: Branding | None = None,
    ha: HaApi | None = None,
    registry: Registry | None = None,
    ha_login: HaLoginClient | None = None,
    scanner: OverviewScanner | None = None,
    scheduler: Scheduler | None = None,
    public_peers: PeerLog | None = None,
    images: ImageService | None = None,
    connectors: ConnectorService | None = None,
    github_accounts: GithubAccounts | None = None,
    voice: VoiceService | None = None,
    house: HouseCheck | None = None,
) -> FastAPI:
    """Domain-Zugang (Cloudflare Tunnel): eigene Anmeldeseite, Entra-Login (und optional Home Assistant), Sitzungs-Cookie.

    Liest absichtlich keine X-Remote-User-*-Header. Die Person steht ausschließlich in der
    serverseitigen Sitzung, die nach erfolgreicher Entra-Anmeldung angelegt wird.
    """
    i18n.set_language(settings.language)
    registry = registry or Registry.from_settings(settings, store)
    ha = ha or HaApi("", HA_WEBSOCKET_URL)
    scanner = scanner or (OverviewScanner(store, ha) if ha.enabled else None)
    house = house or (HouseCheck(store, ha, settings.language) if ha.enabled and settings.house_enabled else None)
    github_accounts = github_accounts or GithubAccounts(store, Vault(VAULT_PATH))
    branding = branding or Branding(BRANDING_DIR, settings, ha)
    busy = busy if busy is not None else {}
    connectors = connectors or make_connectors(settings, store, registry)
    scheduler = scheduler or make_scheduler(settings, store, backend, registry, ha, busy, connectors, github_accounts)
    origin = settings.public_base_url
    version = _asset_version()
    pending = PendingLogins()
    ha_pending = PendingLogins()  # Anmeldung mit Home Assistant (state → Bindung an den Browser)
    start_limit = RateLimiter(10, 600)
    callback_limit = RateLimiter(30, 600)
    access = appaccess.AppAccess(settings, store, registry) if settings.app_access else None  # App-Zugang (nur Domain)

    app = FastAPI(title="HA Copilot (Domain)", docs_url=None, redoc_url=None, openapi_url=None)
    _add_security_headers(app, PUBLIC_SECURITY_HEADERS)

    def client_ip(request: Request) -> str:
        peer = request.client.host if request.client else ""
        if public_peers is not None:
            public_peers.note(peer)
        if peer in settings.public_trusted_proxies:
            forwarded = request.headers.get("cf-connecting-ip", "").strip()
            try:
                return str(ipaddress.ip_address(forwarded))  # nur echte Adressen (kein Müll in Log und Ratenbegrenzung)
            except ValueError:
                pass
        return peer

    def session_profile(request: Request) -> Profile | None:
        profile_id = store.session_profile(request.cookies.get(SESSION_COOKIE, ""), settings.session_days)
        return registry.by_id(profile_id) if profile_id else None

    def signed_in(scope: dict) -> bool:
        return session_profile(Request(scope)) is not None

    app.add_middleware(BodyLimit, signed_in=signed_in)
    app.add_middleware(CollapseSlashes)

    def current_profile(request: Request) -> Profile:
        profile = session_profile(request)
        if profile is None:
            raise HTTPException(status_code=401, detail=tr("Nicht angemeldet"))
        return profile

    def write_guard(request: Request) -> None:
        # Eigener Header (erzwingt Preflight) und Herkunft müssen stimmen.
        if request.headers.get("x-requested-with") != "ki-chat" or request.headers.get("origin") != origin:
            raise HTTPException(status_code=403, detail=tr("Kein Zugriff"))

    def cookie(response: Response, name: str, value: str, max_age: int) -> None:
        response.set_cookie(
            name, value, max_age=max_age, path="/", secure=True, httponly=True, samesite="lax"
        )

    def hand_off_to_app(request: Request, profile: Profile) -> RedirectResponse | None:
        """Kam die Anmeldung aus der App: statt Sitzungs-Cookie zurück in die App (Einmal-Code, kein Cookie im Systembrowser)."""
        handoff = access.finish(request, profile) if access is not None else None
        if handoff is not None:
            handoff.headers["Cache-Control"] = "no-store"
            handoff.delete_cookie(LOGIN_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
            handoff.delete_cookie(appaccess.FLOW_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return handoff

    def back_to_login(code: str) -> RedirectResponse:
        response = RedirectResponse(f"/login?e={code}", status_code=303)
        response.delete_cookie(LOGIN_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return response

    register_branding_routes(app, branding)

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/login", response_class=HTMLResponse)
    def login(request: Request) -> Response:
        client_ip(request)  # merkt sich die Gegenstelle für die Einrichtungsprüfung
        for_app = access is not None and access.flow_for(request) is not None
        if session_profile(request) is not None and not for_app:  # Anmeldung für die App verlangt immer eine frische Anmeldung
            return RedirectResponse("/new", status_code=303)
        return _login_page(branding, version, for_app)

    def app_page(request: Request) -> Response:
        if session_profile(request) is None:
            return RedirectResponse("/login", status_code=303)
        return _index_page(branding, version, "web")

    app.add_api_route("/", app_page, methods=["GET"], response_class=HTMLResponse)
    app.add_api_route("/new", app_page, methods=["GET"], response_class=HTMLResponse)

    @app.get("/new/")
    def new_slash() -> RedirectResponse:  # relative Adressen der Oberfläche brauchen "/new" ohne Schrägstrich
        return RedirectResponse("/new", status_code=308)

    @app.post("/auth/start", dependencies=[Depends(write_guard)])
    async def auth_start(body: StartBody, request: Request) -> JSONResponse:
        ip = client_ip(request)
        if entra is None:
            raise HTTPException(status_code=404, detail=tr("Nicht verfügbar"))
        if not start_limit.allow(ip):
            log.warning("Anmeldung gedrosselt: %s", ip)
            raise HTTPException(status_code=429, detail=tr("Zu viele Versuche"))
        address = body.email.strip().lower()
        if registry.by_upn(address) is None:
            log.warning("Anmeldung für unbekannte Adresse abgewiesen (%s)", ip)
            raise HTTPException(status_code=403, detail=tr("Kein Zugang"))
        state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        verifier, challenge = pkce_pair()
        browser = secrets.token_urlsafe(32)
        try:
            pending.add(state, nonce, verifier, browser)
            url = await entra.authorize_url(state, nonce, challenge, address)
        except OidcError as exc:
            log.error("Anmeldung nicht möglich: %s", exc)
            raise HTTPException(status_code=503, detail=tr("Anmeldung nicht verfügbar")) from None
        response = JSONResponse({"redirect": url})
        cookie(response, LOGIN_COOKIE, browser, 600)
        return response

    @app.get("/auth/callback")
    async def auth_callback(
        request: Request, code: str = "", state: str = "", error: str = ""
    ) -> RedirectResponse:
        ip = client_ip(request)
        if not callback_limit.allow(ip):
            log.warning("Rückkehr von Microsoft gedrosselt: %s", ip)
            return back_to_login("failed")
        browser = request.cookies.get(LOGIN_COOKIE, "")
        started = pending.take(state, browser) if entra is not None and state and browser else None
        if started is None:
            return back_to_login("expired")
        if error or not code:
            log.info("Anmeldung bei Microsoft abgebrochen: %r", error[:40])
            return back_to_login("cancelled" if error == "access_denied" else "failed")
        nonce, verifier = started
        try:
            identity = await entra.complete(code, verifier, nonce)
        except OidcError as exc:
            log.warning("Anmeldung fehlgeschlagen: %s", exc)
            return back_to_login("failed")
        try:
            profile = resolve_entra(registry, store, identity)
        except AccessDenied as exc:
            log.warning("Zugriff verweigert: %s", exc.reason)
            return back_to_login("denied")
        handoff = hand_off_to_app(request, profile)
        if handoff is not None:
            return handoff
        token = store.create_session(profile.id, settings.session_days)
        log.info("Anmeldung: Profil %s", profile.id)
        response = RedirectResponse("/new", status_code=303)
        response.delete_cookie(LOGIN_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        cookie(response, SESSION_COOKIE, token, settings.session_days * 86400)
        return response

    @app.get("/auth/ha-start")
    def ha_start(request: Request) -> Response:
        """Zu Home Assistant weiterleiten (nur mit gesetzter ``ha_url``). Eine gewöhnliche Navigation, kein Schreibzugriff."""
        if ha_login is None:
            return back_to_login("failed")
        ip = client_ip(request)
        if not start_limit.allow(ip):
            log.warning("Anmeldung gedrosselt: %s", ip)
            return back_to_login("throttled")
        state = secrets.token_urlsafe(32)
        browser = secrets.token_urlsafe(32)
        try:
            ha_pending.add(state, "", "", browser)
        except OidcError:
            return back_to_login("failed")
        response = RedirectResponse(ha_login.authorize_url(state), status_code=303)
        cookie(response, LOGIN_COOKIE, browser, 600)
        return response

    @app.get("/auth/ha-callback")
    async def ha_callback(request: Request, code: str = "", state: str = "", error: str = "") -> RedirectResponse:
        ip = client_ip(request)
        if ha_login is None or not callback_limit.allow(ip):
            return back_to_login("failed")
        browser = request.cookies.get(LOGIN_COOKIE, "")
        started = ha_pending.take(state, browser) if state and browser else None
        if started is None:
            return back_to_login("expired")
        if error or not code:
            log.info("Anmeldung bei Home Assistant abgebrochen: %r", error[:40])
            return back_to_login("cancelled" if error == "access_denied" else "failed")
        try:
            identity = await ha_login.complete(code)
        except HaLoginError as exc:
            log.warning("Anmeldung mit Home Assistant fehlgeschlagen: %s", exc)
            return back_to_login("failed")
        profile = registry.admit_ha(identity.user_id, (), identity.name)
        if profile is None:
            log.warning("Zugriff verweigert: Home-Assistant-Benutzer %s ist nicht freigegeben", identity.user_id)
            return back_to_login("denied")
        handoff = hand_off_to_app(request, profile)
        if handoff is not None:
            return handoff
        token = store.create_session(profile.id, settings.session_days)
        log.info("Anmeldung (Home Assistant): Profil %s", profile.id)
        response = RedirectResponse("/new", status_code=303)
        response.delete_cookie(LOGIN_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        cookie(response, SESSION_COOKIE, token, settings.session_days * 86400)
        return response

    @app.post("/auth/logout", status_code=204, dependencies=[Depends(write_guard)])
    def auth_logout(request: Request) -> Response:
        store.delete_session(request.cookies.get(SESSION_COOKIE, ""))
        response = Response(status_code=204)
        response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return response

    if access is not None:
        appaccess.install(
            app, access,
            client_ip=client_ip,
            set_cookie=cookie,
            session_cookie=SESSION_COOKIE,
            addon_version=newslib.latest(),
            auth_methods=lambda: [m for m, on in (("entra", entra is not None), ("ha", ha_login is not None)) if on],
            app_name=settings.app_name,
        )

    # Öffentlicher Link zu einem geteilten Chat: ohne Anmeldung, nur lesen. Der Link besteht aus 43 zufälligen Zeichen
    # (256 Bit); wer ihn nicht kennt, kann ihn nicht erraten. Je Gegenstelle begrenzt, nie für Suchmaschinen, nie gemerkt.
    share_limit = RateLimiter(60, 600)

    def public_share(request: Request, token: str) -> dict:
        ip = client_ip(request)
        if not share_limit.allow(ip):
            raise HTTPException(status_code=429, detail=tr("Zu viele Versuche"))
        if settings.sharing != "public" or not SHARE_TOKEN.fullmatch(token):
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        row = store.share_read(token=token, mode="public") or store.artifact_share_read(token=token, mode="public")
        if row is None:
            raise HTTPException(status_code=404, detail=tr("Nicht gefunden"))
        return row

    @app.get("/s/{token}", response_class=HTMLResponse, include_in_schema=False)
    def shared_page(request: Request, token: str) -> Response:
        # Dieselbe Seite auch bei ungültigem Link (Status 404): sie holt die Daten und zeigt dann die Meldung in der Seitensprache.
        try:
            public_share(request, token)
            status = 200
        except HTTPException as exc:
            status = exc.status_code
        page = _shared_page(branding, version)
        page.status_code = status
        return page

    @app.get("/s/{token}/data", include_in_schema=False)
    def shared_data(request: Request, token: str) -> JSONResponse:
        row = public_share(request, token)
        headers = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow, noarchive"}
        if "content" in row:  # Artefakt: nur der Text, nie eine ausgeführte Seite
            store.artifact_share_count_open(row["id"])
            return JSONResponse(
                {"title": row["title"], "taken_at": row["taken_at"], "expires_at": row["expires_at"],
                 "artifact": {"kind": row["kind"], "language": row["language"], "content": row["content"], "version": row["version"]}},
                headers=headers,
            )
        store.share_count_open(row["id"])
        return JSONResponse(
            {"title": row["title"], "taken_at": row["taken_at"], "expires_at": row["expires_at"], "messages": row["messages"]},
            headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow, noarchive"},
        )

    register_chat_routes(
        app, settings, store, backend, busy, current_profile, write_guard,
        {"mode": "domain", "can_logout": True},
        health, ha, "public", scanner, scheduler, registry, public_peers, images, connectors, github_accounts, voice, house,
    )
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


SNAPSHOT_CHECK_SECONDS = 1800
INCOGNITO_IDLE_MINUTES = 180  # Inkognito-Chats, deren Seite ohne Abmelden verschwand (Handy-Tab beendet), werden nach 3 Stunden gelöscht


async def _snapshot_loop(store: Store) -> None:
    """Etwa einmal am Tag einen Schnappschuss der Datenbank anlegen (die nächtliche HA-Sicherung nimmt ihn mit)."""
    while True:
        age = safety.newest_daily_age(SNAPSHOT_DIR, datetime.now(timezone.utc))
        if age is None or age >= safety.SNAPSHOT_EVERY:
            try:
                path = await asyncio.to_thread(store.snapshot, SNAPSHOT_DIR)
                log.info("Datenbank-Schnappschuss angelegt: %s", path.name)
            except Exception:
                log.exception("Datenbank-Schnappschuss fehlgeschlagen")
        await asyncio.sleep(SNAPSHOT_CHECK_SECONDS)


async def _sweep_loop(backend: ChatBackend, store: Store | None = None, voice_days: int = 0) -> None:
    """Zwischendateien des Claude-Programms, abgelaufene erzeugte Dateien und alte Sprachgespräche regelmäßig entfernen."""
    sweep = getattr(backend, "sweep", None)
    while sweep or store:
        if sweep:
            try:
                await asyncio.to_thread(sweep)
            except Exception:
                log.warning("Aufräumen der Zwischendateien fehlgeschlagen", exc_info=True)
        if store:
            try:
                removed = await asyncio.to_thread(store.outfile_sweep)
                if removed:
                    log.info("%d abgelaufene erzeugte Dateien entfernt", removed)
            except Exception:
                log.warning("Aufräumen der erzeugten Dateien fehlgeschlagen", exc_info=True)
            try:
                packed = await asyncio.to_thread(usagelib.compact, store)
                if packed:
                    log.info("%d ältere Verbrauchseinträge zu Tagessummen verdichtet", packed)
            except Exception:
                log.warning("Verdichten des Verbrauchsprotokolls fehlgeschlagen", exc_info=True)
            try:
                expired = await asyncio.to_thread(store.share_sweep)
                if expired:
                    log.info("%d abgelaufene Chat-Freigaben entfernt", expired)
            except Exception:
                log.warning("Aufräumen der Chat-Freigaben fehlgeschlagen", exc_info=True)
            try:
                left = await asyncio.to_thread(store.incognito_sweep, INCOGNITO_IDLE_MINUTES)
                if left:
                    log.info("%d liegen gebliebene Inkognito-Chats gelöscht", left)
            except Exception:
                log.warning("Aufräumen der Inkognito-Chats fehlgeschlagen", exc_info=True)
            try:
                gone = await asyncio.to_thread(store.voice_sweep, voice_days)
                if gone:
                    log.info("%d alte Sprachgespräche gelöscht", gone)
            except Exception:
                log.warning("Aufräumen der Sprachgespräche fehlgeschlagen", exc_info=True)
        await asyncio.sleep(SWEEP_SECONDS)
    return


RESOLVE_RETRY_SECONDS = 20  # bis Home Assistant nach einem Neustart antwortet
RESOLVE_IDLE_SECONDS = 300  # Benutzername unbekannt: gelegentlich erneut versuchen (Benutzer könnte inzwischen angelegt sein)


async def _resolve_loop(registry: Registry, ha: HaApi) -> None:
    """Benutzernamen aus der Konfiguration zu Home-Assistant-Benutzer-IDs auflösen und die Benutzer ins Protokoll schreiben."""
    listed = False
    while True:
        try:
            users = await ha.users()
        except HaApiError as exc:
            log.info("Home-Assistant-Benutzer noch nicht abrufbar: %s", exc)
            await asyncio.sleep(RESOLVE_RETRY_SECONDS)
            continue
        if not listed:
            listed = True
            for u in users:
                log.info("HA-Benutzer: %s (Anmeldename %s, Person %s) = %s", u["name"] or "-", u["username"] or "-", u["person"] or "-", u["id"])
        for note in registry.apply_ha_users(users):
            (log.info if "zugeordnet" in note else log.warning)("%s", note)
        if not registry.pending():
            return
        await asyncio.sleep(RESOLVE_IDLE_SECONDS)


SCAN_START_DELAY = 30  # Home Assistant nach dem Start erst in Ruhe hochfahren lassen
SCAN_CHECK_SECONDS = 600


async def _scan_loop(scanner: OverviewScanner, settings: Settings) -> None:
    """Den Überblick über Home Assistant beim ersten Start und danach alle ``ha_scan_days`` Tage einlesen."""
    if settings.ha_scan_days <= 0:
        log.info("Smarthome-Überblick: automatisches Einlesen ist aus (ha_scan_days: 0), nur auf Knopfdruck")
        return
    await asyncio.sleep(SCAN_START_DELAY)
    while True:
        try:
            readers = settings.ha_access_default != "none" or any(p.ha_access not in (None, "", "none") for p in settings.profiles)
            if readers and scanner.due(settings.ha_scan_days):
                await scanner.run("auto")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("Smarthome-Überblick: automatischer Lauf fehlgeschlagen", exc_info=True)
        await asyncio.sleep(SCAN_CHECK_SECONDS)


HOUSE_CHECK_SECONDS = 600
HOUSE_START_DELAY = 120  # nach dem Start erst zur Ruhe kommen lassen


async def _house_loop(house: HouseCheck, settings: Settings) -> None:
    """Haus-Check alle ``house.check_hours`` Stunden (ohne KI, nur lesend)."""
    await asyncio.sleep(HOUSE_START_DELAY)
    while True:
        try:
            if house.due(settings.house_check_hours):
                await house.run()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("Haus-Check: automatischer Lauf fehlgeschlagen", exc_info=True)
        await asyncio.sleep(HOUSE_CHECK_SECONDS)


def hub_notifier(settings: Settings, ha: HaApi) -> Callable[[str, str], Awaitable[None]] | None:
    """Meldungen des Server-Hubs in die Glocke von Home Assistant (Server offline u. Ä.). Standard aus (``servers.ha_notifications``):
    Ausfälle fängt in der Regel eine Überwachung wie Zabbix ab; in der Server-Seite stehen sie weiterhin unter „Aktivität“."""
    if not settings.server_ha_notifications:
        return None

    async def notify(title: str, message: str) -> None:
        if not ha.enabled:
            return
        try:
            await ha.call({
                "type": "call_service", "domain": "persistent_notification", "service": "create",
                "service_data": {"title": title[:120], "message": message[:500], "notification_id": "copilot_server_" + hashlib.sha256(title.encode()).hexdigest()[:10]},
            })
        except HaApiError as exc:
            log.warning("Server-Hub: Meldung in Home Assistant fehlgeschlagen: %s", exc)
    return notify


async def _live_loop(apps: list[FastAPI]) -> None:
    """Wächter über offene Live-Gespräche (kosten nach Dauer)."""
    while True:
        await asyncio.sleep(livelib.ALIVE_SECONDS)
        for app in apps:
            try:
                await app.state.live_sessions.sweep()
            except Exception:
                log.warning("Live-Gespräche konnten nicht geprüft werden", exc_info=True)


async def _hub_loop(settings: Settings, store: Store, ha: HaApi) -> None:
    """Server-Hub (Port 8101): nimmt die Verbindungen der Agenten an. Scheitert er (z. B. Port belegt), läuft der Rest des Add-ons weiter."""
    hub = serverlib.hub_for(store, settings, SERVER_DIR, AGENT_BIN_DIR)

    hub.notify = hub_notifier(settings, ha)
    try:
        await hub.serve()
    except asyncio.CancelledError:
        raise
    except Exception:
        log.error("Server-Hub konnte nicht starten (Port %d belegt oder Zertifikate nicht lesbar?)", serverlib.HUB_PORT, exc_info=True)


class _QuietServer(uvicorn.Server):
    """uvicorn ohne eigene Signalbehandlung: sonst löst es SIGTERM nach dem Herunterfahren erneut aus (Exit-Code 143)."""

    @contextlib.contextmanager
    def capture_signals(self):
        yield


async def _serve(
    settings: Settings, store: Store, backend: ChatBackend, health: Health | None = None, ha: HaApi | None = None
) -> None:
    branding = Branding(BRANDING_DIR, settings, ha)
    registry = Registry.from_settings(settings, store)
    def server(app: FastAPI, port: int) -> uvicorn.Server:
        config = uvicorn.Config(
            app,
            host="0.0.0.0",
            port=port,
            log_level="info",
            proxy_headers=False,  # Quelladresse ist immer die echte TCP-Gegenstelle
            server_header=False,
            timeout_graceful_shutdown=5,  # offene Streams nicht ewig abwarten (Supervisor beendet nach ca. 10 s hart)
        )
        return _QuietServer(config)

    busy: dict = {}  # laufende Antworten, gilt für beide Zugänge zusammen (MAX_PARALLEL)
    ha = ha or HaApi("", HA_WEBSOCKET_URL)
    scanner = OverviewScanner(store, ha) if ha.enabled else None  # ein gemeinsamer Stand für beide Zugänge
    house = HouseCheck(store, ha, settings.language) if ha.enabled and settings.house_enabled else None
    github_accounts = GithubAccounts(store, Vault(VAULT_PATH))
    connectors = make_connectors(settings, store, registry)
    scheduler = make_scheduler(settings, store, backend, registry, ha, busy, connectors, github_accounts)
    public_peers = PeerLog()  # Gegenstellen der Domain-Seite (für die Einrichtungsprüfung)
    servers = [server(build_ingress_app(settings, store, backend, busy, health, branding, ha, registry, scanner, scheduler, public_peers, connectors=connectors, github_accounts=github_accounts, house=house), INGRESS_PORT)]
    if settings.public_enabled:
        entra = (
            EntraClient(
                settings.entra_tenant_id,
                settings.entra_client_id,
                settings.entra_client_secret,
                f"{settings.public_base_url}/auth/callback",
            )
            if settings.entra_enabled
            else None
        )
        ha_login = (
            HaLoginClient(settings.ha_url, f"{settings.public_base_url}/", f"{settings.public_base_url}/auth/ha-callback")
            if settings.ha_login_enabled
            else None
        )
        servers.append(
            server(build_public_app(settings, store, backend, entra, busy, health, branding, ha, registry, ha_login, scanner, scheduler, public_peers, connectors=connectors, github_accounts=github_accounts, house=house), PUBLIC_PORT)
        )
        log.info("Domain-Zugang aktiv: %s (Port %d)", settings.public_base_url, PUBLIC_PORT)
    snapshots = asyncio.create_task(_snapshot_loop(store))
    sweeper = asyncio.create_task(_sweep_loop(backend, store, settings.voice_chat_days))
    tasks = [snapshots, sweeper]
    apps = [s.config.app for s in servers]
    if settings.voice_live:
        tasks.append(asyncio.create_task(_live_loop(apps)))
    if settings.schedules_enabled:
        tasks.append(asyncio.create_task(scheduler.loop()))
    if settings.servers_enabled:
        tasks.append(asyncio.create_task(_hub_loop(settings, store, ha)))
    if house is not None:
        tasks.append(asyncio.create_task(_house_loop(house, settings)))
    if ha.enabled:
        tasks.append(asyncio.create_task(_resolve_loop(registry, ha)))
    if scanner is not None and settings.memory_enabled:
        tasks.append(asyncio.create_task(_scan_loop(scanner, settings)))
    elif registry.pending():
        log.warning("Benutzernamen in den Profilen können nicht aufgelöst werden: keine Verbindung zu Home Assistant (bitte ha_user_id eintragen)")
    def stop() -> None:
        log.info("Beenden angefordert, fahre herunter")
        for s in servers:
            s.should_exit = True

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError, RuntimeError):
            loop.add_signal_handler(sig, stop)
    try:
        await asyncio.gather(*(s.serve() for s in servers))
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await scheduler.shutdown()
        for app in apps:
            await app.state.live_sessions.close_all()  # kein Gespräch bei OpenAI offen zurücklassen
        voice = getattr(backend, "voice", None)
        if voice is not None:
            await voice.close_all()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    scrub_environment()
    settings = load_settings()
    i18n.set_language(settings.language)
    if settings.backend == "claude":
        backend: ChatBackend = ClaudeSdkBackend(
            settings.claude_oauth_token, settings.model, DB_PATH.parent, settings.title_model,
            api_key=settings.anthropic_api_key, max_turns=settings.max_turns,
        )
        log.info("KI-Backend: Claude (%s), Standard-Aufwand %s, Schritte je Antwort %s", settings.model, settings.default_effort, settings.max_turns or "unbegrenzt")
    else:
        backend = EchoBackend()
        log.warning("KI-Backend: Echo-Testmodus – es wird KEINE echte KI verwendet")
    if settings.openai_active:
        backend = RouterBackend(backend, OpenAIBackend(settings.openai_chat_key, settings.openai_models[0], max_turns=settings.max_turns))
        log.info("KI-Backend: zusätzlich ChatGPT (%s)", ", ".join(settings.openai_models))
    elif settings.openai_enabled:
        log.warning("ChatGPT ist eingeschaltet, aber es fehlt der OpenAI-Schlüssel (Gruppe Chat oder Bilder): ChatGPT bleibt aus")
    report = safety.prepare(DB_PATH, SNAPSHOT_DIR, settings.restore_snapshot, BRANDING_DIR)
    for line in report.lines:
        (log.error if line.startswith("DATENBANK-FEHLER") else log.info)("Datensicherheit: %s", line)
    store = Store(DB_PATH)
    with contextlib.suppress(OSError):
        os.chmod(DB_PATH.parent, 0o700)  # die Datenbank geht den Browser der Sandbox (eigener Benutzer) nichts an
    store.image_keep_days = settings.image_keep_days
    if (longer := store.outfile_extend_images(settings.image_keep_days)):
        log.info("%d vorhandene Bilder auf %d Tage Aufbewahrung verlängert", longer, settings.image_keep_days)
    store.sync_profiles(p.id for p in settings.profiles)
    if (left := store.incognito_sweep(0)):  # nach einem Absturz liegen gebliebene Inkognito-Chats
        log.info("%d liegen gebliebene Inkognito-Chats gelöscht", left)
    if settings.export_database:
        try:
            dest = safety.export_database(DB_PATH, BRANDING_DIR)
            log.warning("Datenbank-Export liegt in %s (Config-Ordner des Add-ons). Er enthält alle Chats und Sitzungen: nach dem Umzug löschen und die Option export_database ausschalten.", dest.name)
        except (OSError, sqlite3.DatabaseError) as exc:
            log.error("Datenbank-Export fehlgeschlagen: %s", exc)
    health = Health(settings, report.problem)
    for notice in health.notices():
        (log.error if notice["level"] == "error" else log.warning)("Hinweis: %s", notice["text"])
    log.info("Profile geladen: %s", ", ".join(p.id for p in settings.profiles))
    try:
        ha = HaApi(SUPERVISOR_TOKEN, HA_WEBSOCKET_URL, rest_url=HA_REST_URL)
        if not ha.enabled:
            log.info("Keine Verbindung zu Home Assistant (SUPERVISOR_TOKEN fehlt): Benutzernamen-Auflösung und Theme-Übernahme sind aus")
        asyncio.run(_serve(settings, store, backend, health, ha))
    finally:
        with contextlib.suppress(Exception):
            store.incognito_sweep(0)  # beim Beenden (auch vor der Sicherung durch Home Assistant) bleibt nichts zurück
        store.close()


if __name__ == "__main__":
    main()
