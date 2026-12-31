"""SQLite-Datenschicht mit erzwungener Profil-Trennung.

Jede Methode, die Chats oder Nachrichten berührt, verlangt die Profil-ID als
erstes Argument und filtert damit immer. Zusätzlich verhindert ein
zusammengesetzter Fremdschlüssel auf Datenbankebene, dass eine Nachricht einem
anderen Profil gehört als ihr Chat.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import secrets
import json
import sqlite3
import threading
import time
import unicodedata
import uuid
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

log = logging.getLogger("copilot.db")


class _FoldTable(dict):
    """Tabelle für ``str.translate``: Kleinschreibung ohne Akzente, genau ein Zeichen je Zeichen (Positionen bleiben gleich)."""

    def __missing__(self, code: int) -> int:
        ch = chr(code)
        base = (unicodedata.normalize("NFKD", ch)[:1] or ch).lower()[:1] or ch
        self[code] = ord(base)
        return self[code]


_FOLD = _FoldTable()


def fold(text: str | None) -> str:
    """Für die Suche: klein geschrieben und ohne Akzente/Umlautpunkte („Küche“ -> „kuche“); gleiche Länge wie das Original."""
    return (text or "").translate(_FOLD)

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    id          TEXT PRIMARY KEY,
    entra_oid   TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS chats (
    id          TEXT PRIMARY KEY,
    profile_id  TEXT NOT NULL REFERENCES profiles(id),
    title       TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (id, profile_id)
);
CREATE INDEX IF NOT EXISTS idx_chats_profile ON chats(profile_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS projects (
    id          TEXT PRIMARY KEY,
    profile_id  TEXT NOT NULL REFERENCES profiles(id),
    name        TEXT NOT NULL,
    pinned_at   TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (id, profile_id)
);
CREATE INDEX IF NOT EXISTS idx_projects_profile ON projects(profile_id);

CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     TEXT NOT NULL,
    profile_id  TEXT NOT NULL,
    role        TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content     TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (chat_id, profile_id) REFERENCES chats(id, profile_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id, id);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash  TEXT PRIMARY KEY,
    profile_id  TEXT NOT NULL REFERENCES profiles(id),
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_profile ON sessions(profile_id);
"""

KNOWLEDGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id  TEXT NOT NULL,
    project_id  TEXT NOT NULL,
    name        TEXT NOT NULL,
    content     TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (project_id, name),
    FOREIGN KEY (project_id, profile_id) REFERENCES projects(id, profile_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS memories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    scope       TEXT NOT NULL CHECK (scope IN ('household', 'person')),
    owner       TEXT NOT NULL DEFAULT '',
    topic       TEXT NOT NULL,
    content     TEXT NOT NULL,
    author      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    CHECK ((scope = 'household' AND owner = '') OR (scope = 'person' AND owner <> '')),
    UNIQUE (scope, owner, topic COLLATE NOCASE)
);
"""

MEMORY_ORIGINS = ('said', 'inferred', 'manual', 'import')  # Herkunft eines Eintrags; '' = unbekannt (ältere Einträge)

SHARES_SCHEMA = """
CREATE TABLE IF NOT EXISTS chat_shares (
    id          TEXT PRIMARY KEY,
    chat_id     TEXT NOT NULL,
    profile_id  TEXT NOT NULL,
    mode        TEXT NOT NULL CHECK (mode IN ('instance', 'public')),
    token       TEXT NOT NULL UNIQUE,
    title       TEXT NOT NULL,
    snapshot    TEXT NOT NULL,
    taken_at    TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    expires_at  TEXT,
    opens       INTEGER NOT NULL DEFAULT 0,
    UNIQUE (chat_id, mode),
    FOREIGN KEY (chat_id, profile_id) REFERENCES chats(id, profile_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS share_access (
    share_id    TEXT NOT NULL,
    profile_id  TEXT NOT NULL,
    first_at    TEXT NOT NULL,
    last_at     TEXT NOT NULL,
    opens       INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (share_id, profile_id),
    FOREIGN KEY (share_id) REFERENCES chat_shares(id) ON DELETE CASCADE
);
"""

PROJECT_MEMORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS project_memories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id  TEXT NOT NULL,
    project_id  TEXT NOT NULL,
    topic       TEXT NOT NULL,
    content     TEXT NOT NULL,
    author      TEXT NOT NULL DEFAULT '',
    origin      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (project_id, topic COLLATE NOCASE),
    FOREIGN KEY (project_id, profile_id) REFERENCES projects(id, profile_id) ON DELETE CASCADE
);
"""

# Änderungen der KI an Home Assistant (Seite „Haus“, changes.py); before/after sind gepacktes JSON
CHANGES_SCHEMA = """
CREATE TABLE IF NOT EXISTS ha_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    profile_id  TEXT NOT NULL DEFAULT '',
    actor       TEXT NOT NULL DEFAULT '',
    chat_id     TEXT NOT NULL DEFAULT '',
    kind        TEXT NOT NULL,
    action      TEXT NOT NULL,
    ident       TEXT NOT NULL DEFAULT '',
    name        TEXT NOT NULL DEFAULT '',
    before      BLOB,
    after       BLOB,
    undoable    INTEGER NOT NULL DEFAULT 0,
    undone_at   REAL,
    undone_by   TEXT NOT NULL DEFAULT ''
);
"""

STATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS app_state (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
"""

OUTFILES_SCHEMA = """
CREATE TABLE IF NOT EXISTS outfiles (
    id          TEXT PRIMARY KEY,
    profile_id  TEXT NOT NULL,
    chat_id     TEXT NOT NULL,
    name        TEXT NOT NULL,
    mime        TEXT NOT NULL,
    size        INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    origin      TEXT NOT NULL DEFAULT 'ai',
    FOREIGN KEY (chat_id, profile_id) REFERENCES chats(id, profile_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_outfiles_profile ON outfiles(profile_id, created_at);
"""

SKILLS_SCHEMA = """
CREATE TABLE IF NOT EXISTS skills (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id   TEXT NOT NULL,
    name         TEXT NOT NULL,
    description  TEXT NOT NULL,
    enabled      INTEGER NOT NULL DEFAULT 1,
    origin       TEXT NOT NULL DEFAULT 'own',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    UNIQUE (profile_id, name)
);
CREATE TABLE IF NOT EXISTS skill_files (
    skill_id  INTEGER NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
    path      TEXT NOT NULL,
    content   TEXT NOT NULL,
    PRIMARY KEY (skill_id, path)
);
"""

ARTIFACTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS artifacts (
    id          TEXT PRIMARY KEY,
    profile_id  TEXT NOT NULL,
    chat_id     TEXT NOT NULL,
    kind        TEXT NOT NULL,
    language    TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL,
    current     INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    FOREIGN KEY (chat_id, profile_id) REFERENCES chats(id, profile_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_artifacts_chat ON artifacts (profile_id, chat_id);
CREATE TABLE IF NOT EXISTS artifact_versions (
    artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
    n           INTEGER NOT NULL,
    content     TEXT NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    by          TEXT NOT NULL DEFAULT 'ai',
    created_at  TEXT NOT NULL,
    PRIMARY KEY (artifact_id, n)
);
"""

ARTIFACT_SHARES_SCHEMA = """
CREATE TABLE IF NOT EXISTS artifact_shares (
    id          TEXT PRIMARY KEY,
    artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
    profile_id  TEXT NOT NULL,
    mode        TEXT NOT NULL CHECK (mode IN ('instance', 'public')),
    token       TEXT NOT NULL UNIQUE,
    title       TEXT NOT NULL,
    kind        TEXT NOT NULL,
    language    TEXT NOT NULL DEFAULT '',
    content     TEXT NOT NULL,
    version     INTEGER NOT NULL,
    taken_at    TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    expires_at  TEXT,
    opens       INTEGER NOT NULL DEFAULT 0,
    UNIQUE (artifact_id, mode)
);
CREATE TABLE IF NOT EXISTS artifact_share_access (
    share_id    TEXT NOT NULL REFERENCES artifact_shares(id) ON DELETE CASCADE,
    profile_id  TEXT NOT NULL,
    first_at    TEXT NOT NULL,
    last_at     TEXT NOT NULL,
    opens       INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (share_id, profile_id)
);
"""

VARIANTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS answer_versions (
    chat_id     TEXT NOT NULL,
    profile_id  TEXT NOT NULL,
    seq         INTEGER NOT NULL,
    content     TEXT NOT NULL,
    tools       TEXT,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (chat_id, profile_id, seq),
    FOREIGN KEY (chat_id, profile_id) REFERENCES chats(id, profile_id) ON DELETE CASCADE
);
"""

IMAGE_USAGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS image_usage (
    profile_id  TEXT NOT NULL,
    month       TEXT NOT NULL,
    count       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (profile_id, month)
);
"""

TOKEN_USAGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS token_usage (
    profile_id  TEXT NOT NULL,
    month       TEXT NOT NULL,
    provider    TEXT NOT NULL,
    tokens      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (profile_id, month, provider)
);
"""

USAGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS usage_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          INTEGER NOT NULL,
    profile_id  TEXT NOT NULL,
    provider    TEXT NOT NULL,
    model       TEXT NOT NULL DEFAULT '',
    kind        TEXT NOT NULL DEFAULT 'chat',
    tokens_in   INTEGER NOT NULL DEFAULT 0,
    tokens_out  INTEGER NOT NULL DEFAULT 0,
    cost_usd    REAL NOT NULL DEFAULT 0,
    images      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS usage_events_ts ON usage_events (ts);
CREATE TABLE IF NOT EXISTS usage_daily (
    day         TEXT NOT NULL,
    profile_id  TEXT NOT NULL,
    provider    TEXT NOT NULL,
    kind        TEXT NOT NULL,
    calls       INTEGER NOT NULL DEFAULT 0,
    tokens_in   INTEGER NOT NULL DEFAULT 0,
    tokens_out  INTEGER NOT NULL DEFAULT 0,
    cost_usd    REAL NOT NULL DEFAULT 0,
    images      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, profile_id, provider, kind)
);
"""

RESEARCH_SCHEMA = """
CREATE TABLE IF NOT EXISTS research_runs (
    profile_id  TEXT NOT NULL,
    day         TEXT NOT NULL,
    runs        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (profile_id, day)
);
"""

CONNECTORS_SCHEMA = """
CREATE TABLE IF NOT EXISTS connectors (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    scope          TEXT NOT NULL,
    owner          TEXT NOT NULL DEFAULT '',
    name           TEXT NOT NULL,
    description    TEXT NOT NULL DEFAULT '',
    url            TEXT NOT NULL,
    auth           TEXT NOT NULL DEFAULT 'none',
    mode           TEXT NOT NULL DEFAULT 'per_user',
    client_id      TEXT NOT NULL DEFAULT '',
    client_secret  TEXT NOT NULL DEFAULT '',
    scopes         TEXT NOT NULL DEFAULT '',
    extra          TEXT NOT NULL DEFAULT '',
    shared_secret  TEXT NOT NULL DEFAULT '',
    local_ok       INTEGER NOT NULL DEFAULT 0,
    catalog_id     TEXT NOT NULL DEFAULT '',
    created_by     TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    UNIQUE (scope, owner, name)
);
CREATE TABLE IF NOT EXISTS connector_accounts (
    connector_id  INTEGER NOT NULL REFERENCES connectors(id) ON DELETE CASCADE,
    profile_id    TEXT NOT NULL,
    secret        TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'new',
    message       TEXT NOT NULL DEFAULT '',
    enabled       INTEGER NOT NULL DEFAULT 1,
    tools         TEXT NOT NULL DEFAULT '[]',
    tool_state    TEXT NOT NULL DEFAULT '{}',
    tools_at      TEXT NOT NULL DEFAULT '',
    connected_at  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (connector_id, profile_id)
);
CREATE TABLE IF NOT EXISTS connector_icons (
    connector_id  INTEGER PRIMARY KEY REFERENCES connectors(id) ON DELETE CASCADE,
    mime          TEXT NOT NULL,
    data          BLOB NOT NULL,
    rev           INTEGER NOT NULL DEFAULT 1
);
"""

PLUGINS_SCHEMA = """
CREATE TABLE IF NOT EXISTS plugins (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id   TEXT NOT NULL,
    key          TEXT NOT NULL,
    kind         TEXT NOT NULL,
    name         TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    source       TEXT NOT NULL DEFAULT '',
    skills       TEXT NOT NULL DEFAULT '[]',
    connectors   TEXT NOT NULL DEFAULT '[]',
    added_skills TEXT NOT NULL DEFAULT '[]',
    added_connectors TEXT NOT NULL DEFAULT '[]',
    notes        TEXT NOT NULL DEFAULT '[]',
    created_at   TEXT NOT NULL,
    UNIQUE (profile_id, key)
);
"""

DEVICES_SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id               TEXT PRIMARY KEY,
    profile_id       TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    token_hash       TEXT NOT NULL UNIQUE,
    prev_hash        TEXT,
    prev_valid_until TEXT,
    name             TEXT NOT NULL,
    platform         TEXT NOT NULL,
    app_version      TEXT NOT NULL DEFAULT '',
    created_at       TEXT NOT NULL,
    rotated_at       TEXT NOT NULL,
    last_seen_at     TEXT NOT NULL,
    expires_at       TEXT NOT NULL,
    revoked_at       TEXT,
    revoked_reason   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_devices_profile ON devices(profile_id);
CREATE INDEX IF NOT EXISTS idx_devices_prev ON devices(prev_hash);
"""

SERVERS_SCHEMA = """
CREATE TABLE IF NOT EXISTS servers (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    state         TEXT NOT NULL DEFAULT 'pending',
    cert_hash     TEXT NOT NULL UNIQUE,
    created_at    TEXT NOT NULL,
    confirmed_at  TEXT,
    last_seen_at  TEXT,
    last_ip       TEXT NOT NULL DEFAULT '',
    info          TEXT NOT NULL DEFAULT '{}',
    key_id        TEXT NOT NULL DEFAULT '',
    prev_cert_hash TEXT NOT NULL DEFAULT '',
    cert_renewed_at TEXT
);
CREATE TABLE IF NOT EXISTS server_keys (
    id          TEXT PRIMARY KEY,
    key_hash    TEXT NOT NULL UNIQUE,
    label       TEXT NOT NULL DEFAULT '',
    created_by  TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    max_uses    INTEGER NOT NULL,
    uses        INTEGER NOT NULL DEFAULT 0,
    revoked_at  TEXT
);
CREATE TABLE IF NOT EXISTS server_audit (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,
    server_id   TEXT NOT NULL DEFAULT '',
    server_name TEXT NOT NULL DEFAULT '',
    actor       TEXT NOT NULL DEFAULT '',
    kind        TEXT NOT NULL,
    summary     TEXT NOT NULL,
    command     TEXT NOT NULL DEFAULT '',
    result      TEXT NOT NULL DEFAULT '',
    detail      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_server_audit_ts ON server_audit(ts);
CREATE INDEX IF NOT EXISTS idx_server_audit_server ON server_audit(server_id, ts);
"""

UPDATEPLANS_SCHEMA = """
CREATE TABLE IF NOT EXISTS server_update_plans (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    enabled      INTEGER NOT NULL DEFAULT 0,
    mode         TEXT NOT NULL DEFAULT 'security',
    weekday      INTEGER NOT NULL DEFAULT 7,
    window_start TEXT NOT NULL DEFAULT '02:00',
    window_end   TEXT NOT NULL DEFAULT '03:00',
    grace_days   INTEGER NOT NULL DEFAULT 0,
    skip_slot    TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    updated_at   TEXT,
    updated_by   TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS server_update_plan_members (
    server_id TEXT PRIMARY KEY,
    plan_id   TEXT NOT NULL,
    position  INTEGER NOT NULL DEFAULT 0,
    paused    INTEGER NOT NULL DEFAULT 0,
    added_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_plan_members_plan ON server_update_plan_members(plan_id, position);
"""

AUTOUPDATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS server_autoupdate (
    server_id   TEXT PRIMARY KEY,
    enabled     INTEGER NOT NULL DEFAULT 0,
    mode        TEXT NOT NULL DEFAULT 'security',
    weekday     INTEGER NOT NULL DEFAULT 7,
    at_time     TEXT NOT NULL DEFAULT '03:30',
    grace_days  INTEGER NOT NULL DEFAULT 0,
    last_slot   TEXT NOT NULL DEFAULT '',
    skip_slot   TEXT NOT NULL DEFAULT '',
    preview     TEXT NOT NULL DEFAULT '',
    preview_at  TEXT,
    updated_at  TEXT,
    updated_by  TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS server_autoupdate_overrides (
    server_id   TEXT NOT NULL,
    package     TEXT NOT NULL,
    decision    TEXT NOT NULL,
    once        INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (server_id, package)
);
CREATE TABLE IF NOT EXISTS server_autoupdate_seen (
    server_id   TEXT NOT NULL,
    package     TEXT NOT NULL,
    candidate   TEXT NOT NULL,
    first_seen  TEXT NOT NULL,
    PRIMARY KEY (server_id, package)
);
CREATE TABLE IF NOT EXISTS server_autoupdate_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    server_id   TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    trigger     TEXT NOT NULL DEFAULT 'schedule',
    actor       TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'running',
    summary     TEXT NOT NULL DEFAULT '',
    detail      TEXT NOT NULL DEFAULT '',
    installed   TEXT NOT NULL DEFAULT '[]',
    held_back   INTEGER NOT NULL DEFAULT 0,
    new_failed  TEXT NOT NULL DEFAULT '[]',
    reboot      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_autoupdate_runs ON server_autoupdate_runs(server_id, id);
"""

STYLES_SCHEMA = """
CREATE TABLE IF NOT EXISTS styles (
    id           TEXT PRIMARY KEY,
    profile_id   TEXT NOT NULL,
    name         TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    instructions TEXT NOT NULL,
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_styles_profile ON styles(profile_id);
"""

GITHUB_SCHEMA = """
CREATE TABLE IF NOT EXISTS github_accounts (
    profile_id    TEXT PRIMARY KEY,
    token         TEXT NOT NULL,
    login         TEXT NOT NULL DEFAULT '',
    via           TEXT NOT NULL DEFAULT '',
    connected_at  TEXT NOT NULL DEFAULT '',
    refresh       TEXT NOT NULL DEFAULT '',
    expires_at    REAL NOT NULL DEFAULT 0
);
"""

SCHEDULES_SCHEMA = """
CREATE TABLE IF NOT EXISTS schedules (
    id           TEXT PRIMARY KEY,
    profile_id   TEXT NOT NULL REFERENCES profiles(id),
    name         TEXT NOT NULL,
    prompt       TEXT NOT NULL,
    freq         TEXT NOT NULL,
    at_time      TEXT NOT NULL,
    days         TEXT NOT NULL DEFAULT '',
    enabled      INTEGER NOT NULL DEFAULT 1,
    model        TEXT NOT NULL DEFAULT '',
    web          INTEGER NOT NULL DEFAULT 1,
    notify       TEXT NOT NULL DEFAULT 'chat',
    next_run     INTEGER,
    last_run     INTEGER,
    last_status  TEXT NOT NULL DEFAULT '',
    last_note    TEXT NOT NULL DEFAULT '',
    last_chat_id TEXT NOT NULL DEFAULT '',
    runs         INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_schedules_profile ON schedules(profile_id, created_at);
CREATE INDEX IF NOT EXISTS idx_schedules_due ON schedules(enabled, next_run);
"""

SCHEDULE_FIELDS = (
    "id, name, prompt, freq, at_time, days, enabled, model, web, notify, next_run, last_run, "
    "last_status, last_note, last_chat_id, runs, created_at"
)
SCHEDULE_LIMIT = 20  # geplante Aufgaben je Person

# Einträge, die das Add-on selbst aus Home Assistant anlegt (Smarthome-Überblick), erkennt man am Verfasser und am Themenpräfix.
AUTO_AUTHOR = "ha-scan"
AUTO_PREFIX = "HA · "

# Wird nach dem Nachrüsten der Spalten angelegt. Die Trigger sichern auf Datenbankebene, dass ein Chat
# nur zu einem Projekt desselben Profils gehören kann.
MIGRATION_OBJECTS = """
CREATE INDEX IF NOT EXISTS idx_chats_project ON chats(project_id);

CREATE TRIGGER IF NOT EXISTS chats_project_profile_insert
BEFORE INSERT ON chats WHEN NEW.project_id IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'project belongs to another profile')
    WHERE NOT EXISTS (SELECT 1 FROM projects WHERE id = NEW.project_id AND profile_id = NEW.profile_id);
END;

CREATE TRIGGER IF NOT EXISTS chats_project_profile_update
BEFORE UPDATE OF project_id, profile_id ON chats WHEN NEW.project_id IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'project belongs to another profile')
    WHERE NOT EXISTS (SELECT 1 FROM projects WHERE id = NEW.project_id AND profile_id = NEW.profile_id);
END;

CREATE TRIGGER IF NOT EXISTS projects_release_chats
AFTER DELETE ON projects
BEGIN
    UPDATE chats SET project_id = NULL WHERE project_id = OLD.id;
END;
"""

SESSION_MAX_DAYS = 90
APP_SESSION_DAYS = 7  # Sitzungs-Cookie im WebView der App: kurz, wird still über das Gerätetoken erneuert
DEVICE_MAX_DAYS = 180  # harte Obergrenze für ein Gerät seit dem Anlegen, danach neue Anmeldung
DEVICE_GRACE_SECONDS = 300  # nach einer Erneuerung gilt das alte Token noch kurz (verlorene Antwort, Doppelaufruf)
DEVICE_KEEP_DAYS = 30  # gesperrte oder abgelaufene Geräte bleiben so lange in der Liste
DEVICE_PREFIX = "hcd_"
SCHEMA_VERSION = 41  # 41: Stimme beim Sprechen je Person (profiles.voice_gender); 40: Herkunfts-Chat der Projektnotizen und Projektgedächtnis-Einträge (knowledge.chat_id, project_memories.chat_id: beim Verschieben eines Chats fragt die Oberfläche, ob sie mitkommen); 38: automatische Aktualisierung der Server (server_autoupdate, _overrides, _seen, _runs); 37: Zertifikatserneuerung der Server (servers.prev_cert_hash, cert_renewed_at: das alte Zertifikat gilt kurz weiter); 36: Linux-Server (servers, server_keys, server_audit: Hub im Add-on, Registrierungsschlüssel, Protokoll); 35: Projektbeschreibung (projects.description, nur zur Anzeige in der Projektansicht); 34: zuletzt gesehenes HA-Theme je Person (profiles.ha_look, JSON); 33: ablaufende GitHub-Tokens (github_accounts.refresh, expires_at: Erneuerungs-Token verschlüsselt, Ablaufzeit); 32: Hintergrund-Design je Person (profiles.design); 31: App-Zugang (devices: Geräte der mobilen App mit Token-Hash, sessions.device_id); 30: Artefakte teilen (artifact_shares, artifact_share_access); 29: Artefakte (artifacts, artifact_versions); 28: Fassungen der letzten Antwort (answer_versions, chats.answer_seq); 27: Verbrauchsprotokoll (usage_events je Aufruf, usage_daily als Tagessumme älterer Einträge); 26: Schreibstile (styles, chats.style_id, profiles.default_style); 25: Archiv (chats.archived_at: archivierte Chats verschwinden aus den Listen, bleiben aber auffindbar); 24: Freigaben in der Instanz nur mit Link (share_access: wer den Link geöffnet hat; chat_shares.opens: Abrufe des öffentlichen Links); 23: geteilte Chats (chat_shares, chats.imported), Gedächtnis je Projekt (project_memories), Herkunft der Gedächtniseinträge (origin) und Originaldateien im Projekt (knowledge.file_id, file_size, mime, origin); 22: Standardmodell je Person (profiles.default_model) und Tokenzähler je Person, Monat und Anbieter (token_usage); 21: Art des Chats (chats.kind: 'voice' = Sprachgespräch außerhalb eines Chats, nicht in der Liste); 20: persönliche GitHub-Konten (github_accounts, Token verschlüsselt); 19: Plugins/Pakete je Person (plugins); 18: eigene Anweisungen je Person (profiles.instructions); 17: Logos der Konnektoren (connector_icons); 16: Konnektoren (connectors, connector_accounts); 15: Skills (skills, skill_files); 14: Bildzähler je Person und Monat (image_usage); 13: Herkunft der Dateien (outfiles.origin: angehängt oder erzeugt); 12: geplante Aufgaben (schedules, chats.schedule_id); 11: Modell je Chat; 10: erzeugte Dateien (outfiles); 9: Zustandstabelle (Stand des Smarthome-Überblicks); 8: Projektkontext und Gedächtnis; 7: Aktionsprotokoll der Antworten (HA-Werkzeuge); 2: Projekte, Anpinnen, Zusammenfassungen; 3: Anhang-Angaben; 4: Projektanweisungen; 5: Name/HA-Benutzer automatischer Profile; 6: Lesestatus der Chats (siehe Store._migrate)
INSTRUCTIONS_MAX = 4000
DESCRIPTION_MAX = 300  # Zeichen der Projektbeschreibung
CHAT_FIELDS = "id, title, created_at, updated_at, pinned_at, archived_at, project_id, unread, model, style_id, schedule_id, kind, imported"


def _chat(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["pinned"] = data.pop("pinned_at") is not None
    data["archived"] = data.pop("archived_at", None) is not None
    data["unread"] = bool(data.get("unread"))
    data["imported"] = bool(data.get("imported"))
    return data


def _schedule(row: sqlite3.Row) -> dict[str, Any]:
    data = {k: row[k] for k in row.keys() if k != "profile_id"}
    data["at"] = data.pop("at_time")
    data["enabled"] = bool(data["enabled"])
    data["web"] = bool(data["web"])
    return data


def _project(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["pinned"] = data.pop("pinned_at") is not None
    return data


def _attachments(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except ValueError:
        return []
    out = []
    for i in items:
        if not isinstance(i, dict):
            continue
        entry = {"name": str(i.get("name", "Datei")), "kind": str(i.get("kind", "text")), "size": int(i.get("size", 0))}
        if i.get("pasted") and isinstance(i.get("text"), str):  # eingefügter Text bleibt im Chat (siehe attachments.Attachment.meta)
            entry.update(pasted=True, text=i["text"])
        if _FILE_ID.fullmatch(str(i.get("file_id", ""))):  # abgelegte Kopie eines Bildes (outfiles): so bleibt es im Chat sichtbar
            entry["file_id"] = str(i["file_id"])
        out.append(entry)
    return out


def _tools(raw: str | None) -> list[dict[str, Any]]:
    """Protokoll der Aktionen in Home Assistant, die zu einer Antwort gehören."""
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except ValueError:
        return []
    out = []
    for i in items:
        if not isinstance(i, dict):
            continue
        entry = {"label": str(i.get("label", ""))[:200], "kind": str(i.get("kind", "read")), "status": str(i.get("status", "ok")), "note": str(i.get("note", ""))[:300]}
        file = i.get("file")
        if isinstance(file, dict) and _FILE_ID.fullmatch(str(file.get("id", ""))):
            entry["file"] = {"id": str(file["id"]), "name": str(file.get("name", ""))[:150], "size": int(file.get("size", 0) or 0)}
            if file.get("image") is True:  # Bild: Maße, Fassung und Herkunft für die Vorschau
                entry["file"].update(
                    image=True, w=int(file.get("w", 0) or 0), h=int(file.get("h", 0) or 0), version=int(file.get("version", 1) or 1),
                    engine=str(file.get("engine", ""))[:10],
                )
        art = i.get("artifact")
        if isinstance(art, dict) and re.fullmatch(r"[0-9a-f]{12}", str(art.get("id", ""))):
            entry["artifact"] = {
                "id": str(art["id"]), "title": str(art.get("title", ""))[:120], "kind": str(art.get("kind", ""))[:10],
                "language": str(art.get("language", ""))[:20], "version": int(art.get("version", 1) or 1),
            }
        link = str(i.get("link", ""))
        if link.startswith("https://github.com/") and len(link) < 400:
            entry["link"] = link
        undo = i.get("undo")
        if isinstance(undo, dict) and undo.get("scope") in ("household", "person", "project") and isinstance(undo.get("topic"), str):
            entry["undo"] = {
                "scope": undo["scope"], "topic": undo["topic"][:60], "project": str(undo.get("project") or "")[:64],
                "prev": undo["prev"][:2000] if isinstance(undo.get("prev"), str) else None,
                "now": undo["now"][:2000] if isinstance(undo.get("now"), str) else None,
            }
        ctx = i.get("context")
        if isinstance(ctx, dict) and isinstance(ctx.get("id"), int) and isinstance(ctx.get("name"), str):  # Notiz im Projektkontext: Karte unter der Antwort
            entry["context"] = {
                "project": str(ctx.get("project") or "")[:64], "id": ctx["id"], "name": ctx["name"][:200],
                "verb": ctx.get("verb") if ctx.get("verb") in ("created", "appended", "replaced") else "created",
            }
        asked = i.get("question")
        if isinstance(asked, list):  # beantwortete Rückfrage (ask_user): je Frage Frage und Antwort, dazu die Stelle im Text
            entry["question"] = [
                {"question": str(q.get("question", ""))[:300], "answer": str(q.get("answer", ""))[:400], **({"skipped": True} if q.get("skipped") is True else {})}
                for q in asked[:4] if isinstance(q, dict)
            ]
            at = i.get("at")
            entry["at"] = at if isinstance(at, int) and not isinstance(at, bool) and 0 <= at <= 10_000_000 else 0
        if i.get("own") is True:
            entry["own"] = True
        out.append(entry)
    return out


SNIPPET_BEFORE = 50
SNIPPET_AFTER = 90


def _snippet(texts: list[str], terms: list[str]) -> dict[str, Any]:
    """Ausschnitt um die erste Fundstelle in den Nachrichten: ``{"snippet": str, "hl": [[von, bis], ...]}``."""
    for text in texts:
        low = fold(text)
        spots = [(low.find(t), t) for t in terms if t in low]
        if not spots:
            continue
        pos = min(p for p, _ in spots)
        start = max(0, pos - SNIPPET_BEFORE)
        end = min(len(text), pos + SNIPPET_AFTER)
        if start > 0:  # nicht mitten im Wort anfangen
            space = text.find(" ", start, pos)
            start = space + 1 if space != -1 else start
        piece = re.sub(r"\s", " ", text[start:end])
        lead = "…" if start > 0 else ""
        out = lead + piece
        hl: list[list[int]] = []
        low_piece = low[start:end]
        for term in terms:
            at = 0
            while (i := low_piece.find(term, at)) != -1:
                hl.append([len(lead) + i, len(lead) + i + len(term)])
                at = i + len(term)
        hl.sort()
        merged: list[list[int]] = []
        for a, b in hl:
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        return {"snippet": out + ("…" if end < len(text) else ""), "hl": merged}
    return {"snippet": "", "hl": []}


_FILE_ID = re.compile(r"^[0-9a-f]{32}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _require(profile_id: str) -> str:
    if not isinstance(profile_id, str) or not profile_id:
        raise ValueError("profile_id ist erforderlich")
    return profile_id



def _free_name(name: str, taken: set[str], split_ext: bool) -> str:
    """``name``, wenn frei (ohne Beachtung der Groß-/Kleinschreibung), sonst mit „ (2)“, „ (3)“ … vor der Dateiendung."""
    lowered = {t.lower() for t in taken}
    if name.lower() not in lowered:
        return name
    stem, dot, ext = name.rpartition(".") if split_ext and "." in name.rsplit("/", 1)[-1] else (name, "", "")
    number = 2
    while f"{stem} ({number}){dot}{ext}".lower() in lowered:
        number += 1
    return f"{stem} ({number}){dot}{ext}"

class Store:
    def __init__(self, path: Path | str) -> None:
        self._lock = threading.RLock()
        self.image_keep_days = 30  # Mindestdauer für Bilder in Chats; main.py setzt sie aus images.keep_days
        self.pfiles_dir = Path(path).parent / "project_files"  # Originale der Projektdateien; die Angaben stehen in der Tabelle knowledge
        self.files_dir = Path(path).parent / "outfiles"  # erzeugte Dateien (Inhalt); die Angaben dazu stehen in der Tabelle outfiles
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA secure_delete = ON")  # gelöschte Inhalte (z. B. Inkognito-Chats) werden überschrieben, nicht nur ausgetragen
        self._conn.create_function("fold", 1, fold, deterministic=True)
        self._conn.execute("PRAGMA journal_mode = WAL")
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)
            self._migrate()

    def _migrate(self) -> None:
        """Spalten und Trigger nachrüsten (bestehende Datenbanken bleiben erhalten)."""
        columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(chats)")}
        if "pinned_at" not in columns:
            self._conn.execute("ALTER TABLE chats ADD COLUMN pinned_at TEXT")
        if "project_id" not in columns:
            self._conn.execute("ALTER TABLE chats ADD COLUMN project_id TEXT")
        if "unread" not in columns:
            self._conn.execute("ALTER TABLE chats ADD COLUMN unread INTEGER NOT NULL DEFAULT 0")  # 1 = neue Antwort noch nicht gesehen
        if "summary" not in columns:
            self._conn.execute("ALTER TABLE chats ADD COLUMN summary TEXT")
        if "model" not in columns:
            self._conn.execute("ALTER TABLE chats ADD COLUMN model TEXT NOT NULL DEFAULT ''")  # zuletzt gewähltes Modell dieses Chats ('' = Standard)
        if "schedule_id" not in columns:
            self._conn.execute("ALTER TABLE chats ADD COLUMN schedule_id TEXT NOT NULL DEFAULT ''")  # Chat entstand durch eine geplante Aufgabe
        if "summary_upto" not in columns:
            self._conn.execute("ALTER TABLE chats ADD COLUMN summary_upto INTEGER")
        if "imported" not in columns:  # Verlauf aus einem geteilten Chat übernommen: fremder Inhalt, Änderungen fragen immer nach
            self._conn.execute("ALTER TABLE chats ADD COLUMN imported INTEGER NOT NULL DEFAULT 0")
        if "style_id" not in columns:  # Schreibstil dieses Chats ('' = Standard der Person, 'none' = ohne Stil)
            self._conn.execute("ALTER TABLE chats ADD COLUMN style_id TEXT NOT NULL DEFAULT ''")
        if "answer_seq" not in columns:  # welche Fassung der letzten Antwort gerade angezeigt wird (answer_versions.seq)
            self._conn.execute("ALTER TABLE chats ADD COLUMN answer_seq INTEGER")
        if "archived_at" not in columns:  # Archiv: aus den Listen genommen, aber weiter auffindbar (Suche, „Alle Chats“, Projekt)
            self._conn.execute("ALTER TABLE chats ADD COLUMN archived_at TEXT")
        if "kind" not in columns:
            self._conn.execute("ALTER TABLE chats ADD COLUMN kind TEXT NOT NULL DEFAULT ''")  # 'voice' = Sprachgespräch außerhalb eines Chats (nicht in der Liste)
        profile_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(profiles)")}
        if "label" not in profile_columns:
            self._conn.execute("ALTER TABLE profiles ADD COLUMN label TEXT")  # nur bei automatisch angelegten HA-Profilen
        if "ha_user_id" not in profile_columns:
            self._conn.execute("ALTER TABLE profiles ADD COLUMN ha_user_id TEXT")
        if "instructions" not in profile_columns:
            self._conn.execute("ALTER TABLE profiles ADD COLUMN instructions TEXT NOT NULL DEFAULT ''")  # „Meine Anweisungen“ für alle Chats der Person
        if "default_model" not in profile_columns:
            self._conn.execute("ALTER TABLE profiles ADD COLUMN default_model TEXT NOT NULL DEFAULT ''")  # Standardmodell der Person für neue Chats ('' = Auto)
        if "design" not in profile_columns:
            self._conn.execute("ALTER TABLE profiles ADD COLUMN design TEXT NOT NULL DEFAULT ''")  # Hintergrund-Muster der Oberfläche ('' = Standard: Punktraster)
        if "ha_look" not in profile_columns:
            self._conn.execute("ALTER TABLE profiles ADD COLUMN ha_look TEXT NOT NULL DEFAULT ''")  # zuletzt gesehenes HA-Theme ({mode, vars}); gilt beim Zugriff ohne Home Assistant (Domain)
        if "voice_gender" not in profile_columns:
            self._conn.execute("ALTER TABLE profiles ADD COLUMN voice_gender TEXT NOT NULL DEFAULT ''")  # Stimme beim Sprechen: '' = weiblich (Standard), 'male'
        if "default_style" not in profile_columns:
            self._conn.execute("ALTER TABLE profiles ADD COLUMN default_style TEXT NOT NULL DEFAULT ''")  # Standardstil der Person für Chats ohne eigene Wahl
        github_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(github_accounts)")}
        if github_columns and "refresh" not in github_columns:  # GitHub-Tokens, die ablaufen und erneuert werden können
            self._conn.execute("ALTER TABLE github_accounts ADD COLUMN refresh TEXT NOT NULL DEFAULT ''")
            self._conn.execute("ALTER TABLE github_accounts ADD COLUMN expires_at REAL NOT NULL DEFAULT 0")
        project_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(projects)")}
        if "instructions" not in project_columns:
            self._conn.execute("ALTER TABLE projects ADD COLUMN instructions TEXT NOT NULL DEFAULT ''")
        if "description" not in project_columns:
            self._conn.execute("ALTER TABLE projects ADD COLUMN description TEXT NOT NULL DEFAULT ''")  # kurze Beschreibung unter dem Titel der Projektansicht
        message_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(messages)")}
        if "attachments" not in message_columns:
            self._conn.execute("ALTER TABLE messages ADD COLUMN attachments TEXT")  # JSON: nur Name, Art, Größe
        if "tools" not in message_columns:
            self._conn.execute("ALTER TABLE messages ADD COLUMN tools TEXT")  # JSON: Aktionen in Home Assistant (Beschriftung, Art, Ergebnis)
        self._conn.executescript(KNOWLEDGE_SCHEMA)
        knowledge_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(knowledge)")}
        if "file_id" not in knowledge_columns:  # Original der Datei auf der Platte (Ordner project_files), Text steht weiter in content
            self._conn.execute("ALTER TABLE knowledge ADD COLUMN file_id TEXT")
            self._conn.execute("ALTER TABLE knowledge ADD COLUMN file_size INTEGER NOT NULL DEFAULT 0")
            self._conn.execute("ALTER TABLE knowledge ADD COLUMN mime TEXT NOT NULL DEFAULT ''")
            self._conn.execute("ALTER TABLE knowledge ADD COLUMN origin TEXT NOT NULL DEFAULT 'upload'")  # upload = von der Person, ai = von der KI abgelegt
        memory_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(memories)")}
        if "origin" not in memory_columns:  # Herkunft: '' unbekannt, said = von der Person gesagt, inferred = von der KI abgeleitet, manual = selbst eingetragen, import
            self._conn.execute("ALTER TABLE memories ADD COLUMN origin TEXT NOT NULL DEFAULT ''")
        self._conn.executescript(PROJECT_MEMORY_SCHEMA)
        if "chat_id" not in knowledge_columns:  # Chat, in dem die KI die Notiz angelegt hat (leer = hochgeladen oder älter)
            self._conn.execute("ALTER TABLE knowledge ADD COLUMN chat_id TEXT")
        if "chat_id" not in {r["name"] for r in self._conn.execute("PRAGMA table_info(project_memories)")}:
            self._conn.execute("ALTER TABLE project_memories ADD COLUMN chat_id TEXT")
        self._conn.executescript(SHARES_SCHEMA)
        share_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(chat_shares)")}
        if "opens" not in share_columns:  # Abrufe des öffentlichen Links (ältere Freigaben ab 0.56.0)
            self._conn.execute("ALTER TABLE chat_shares ADD COLUMN opens INTEGER NOT NULL DEFAULT 0")
        self._conn.executescript(RESEARCH_SCHEMA)
        self._conn.executescript(STATE_SCHEMA)
        self._conn.executescript(CHANGES_SCHEMA)
        self._conn.executescript(OUTFILES_SCHEMA)
        outfile_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(outfiles)")}
        if "origin" not in outfile_columns:
            self._conn.execute("ALTER TABLE outfiles ADD COLUMN origin TEXT NOT NULL DEFAULT 'ai'")  # 'ai' = erzeugt/bearbeitet, 'attached' = von der Person angehängt
        self._conn.executescript(IMAGE_USAGE_SCHEMA)
        self._conn.executescript(TOKEN_USAGE_SCHEMA)
        self._conn.executescript(SKILLS_SCHEMA)
        self._conn.executescript(CONNECTORS_SCHEMA)
        self._conn.executescript(PLUGINS_SCHEMA)
        self._conn.executescript(GITHUB_SCHEMA)
        self._conn.executescript(STYLES_SCHEMA)
        self._conn.executescript(DEVICES_SCHEMA)
        self._conn.executescript(SERVERS_SCHEMA)
        self._conn.executescript(AUTOUPDATE_SCHEMA)
        self._conn.executescript(UPDATEPLANS_SCHEMA)
        server_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(servers)")}
        if "prev_cert_hash" not in server_columns:
            self._conn.execute("ALTER TABLE servers ADD COLUMN prev_cert_hash TEXT NOT NULL DEFAULT ''")
        if "cert_renewed_at" not in server_columns:
            self._conn.execute("ALTER TABLE servers ADD COLUMN cert_renewed_at TEXT")
        session_columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(sessions)")}
        if "device_id" not in session_columns:
            self._conn.execute("ALTER TABLE sessions ADD COLUMN device_id TEXT")  # gesetzt bei Sitzungen, die ein App-Gerät erzeugt hat
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_device ON sessions(device_id)")
        self._conn.executescript(USAGE_SCHEMA)
        self._conn.executescript(VARIANTS_SCHEMA)
        self._conn.executescript(ARTIFACTS_SCHEMA)
        self._conn.executescript(ARTIFACT_SHARES_SCHEMA)
        self._conn.executescript(SCHEDULES_SCHEMA)
        self._conn.executescript(MIGRATION_OBJECTS)
        self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def snapshot(self, snap_dir: Path, prefix: str = "copilot-") -> Path:
        """Konsistenter Schnappschuss der laufenden Datenbank (siehe safety.py)."""
        from .safety import snapshot_live

        with self._lock:
            return snapshot_live(self._conn, snap_dir, prefix)

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # alles in die Hauptdatei, bevor HA sichert
            except sqlite3.Error:
                pass
            self._conn.close()

    def sync_profiles(self, profile_ids: Iterable[str]) -> None:
        """Profile aus der Konfiguration eintragen. Entfernte Profile behalten ihre Daten."""
        with self._lock, self._conn:
            for pid in profile_ids:
                self._conn.execute(
                    "INSERT OR IGNORE INTO profiles (id) VALUES (?)", (_require(pid),)
                )

    def remember_ha_profile(self, profile_id: str, label: str, ha_user_id: str) -> None:
        """Automatisch zugelassenen HA-Benutzer festhalten (Anzeigename für Domain-Sitzungen nach einem Neustart)."""
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO profiles (id) VALUES (?)", (_require(profile_id),))
            self._conn.execute("UPDATE profiles SET label = ?, ha_user_id = ? WHERE id = ?", (label, ha_user_id, profile_id))

    def recall_ha_profile(self, profile_id: str) -> tuple[str, str] | None:
        """(Anzeigename, HA-Benutzer-ID) eines automatisch zugelassenen Profils oder ``None``."""
        with self._lock:
            row = self._conn.execute(
                "SELECT label, ha_user_id FROM profiles WHERE id = ? AND ha_user_id IS NOT NULL", (profile_id,)
            ).fetchone()
        return (row["label"] or "", row["ha_user_id"]) if row else None

    # ------------------------------------------------------- Entra-Zuordnung

    def profile_id_for_oid(self, oid: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT id FROM profiles WHERE entra_oid = ?", (oid,)).fetchone()
        return row["id"] if row else None

    def bind_oid(self, profile_id: str, oid: str) -> bool:
        """oid beim ersten Login an das Profil binden. False, wenn es schon anders belegt ist."""
        _require(profile_id)
        try:
            with self._lock, self._conn:
                cur = self._conn.execute(
                    "UPDATE profiles SET entra_oid = ? WHERE id = ? AND entra_oid IS NULL",
                    (oid, profile_id),
                )
                if cur.rowcount == 1:
                    return True
                row = self._conn.execute(
                    "SELECT entra_oid FROM profiles WHERE id = ?", (profile_id,)
                ).fetchone()
                return bool(row) and row["entra_oid"] == oid
        except sqlite3.IntegrityError:  # oid gehört bereits einem anderen Profil
            return False

    # ---------------------------------------------------------------- Sitzungen

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def create_session(self, profile_id: str, days: int, device_id: str | None = None) -> str:
        """Neue Sitzung anlegen. Gespeichert wird nur der Hash des Tokens. ``device_id``: Sitzung eines App-Geräts."""
        _require(profile_id)
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO sessions (token_hash, profile_id, created_at, expires_at, device_id) VALUES (?, ?, ?, ?, ?)",
                (self._hash(token), profile_id, now.isoformat(timespec="seconds"),
                 (now + timedelta(days=days)).isoformat(timespec="seconds"), device_id),
            )
            self._conn.execute(
                "DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(timespec="seconds"),)
            )
        return token

    def session_profile(self, token: str, days: int) -> str | None:
        """Profil-ID zur Sitzung, solange sie gültig ist. Verlängert sie höchstens täglich.

        Sitzungen eines App-Geräts gelten nur, solange das Gerät nicht gesperrt oder abgelaufen ist, und werden höchstens
        auf ``APP_SESSION_DAYS`` verlängert.
        """
        if not token:
            return None
        now = datetime.now(timezone.utc)
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT profile_id, created_at, expires_at, device_id FROM sessions WHERE token_hash = ?",
                (self._hash(token),),
            ).fetchone()
            if not row:
                return None
            created = datetime.fromisoformat(row["created_at"])
            if row["expires_at"] < now.isoformat(timespec="seconds") or now - created > timedelta(days=SESSION_MAX_DAYS):
                self._conn.execute("DELETE FROM sessions WHERE token_hash = ?", (self._hash(token),))
                return None
            if row["device_id"]:
                device = self._conn.execute(
                    "SELECT expires_at, revoked_at FROM devices WHERE id = ?", (row["device_id"],)
                ).fetchone()
                if device is None or device["revoked_at"] or device["expires_at"] < now.isoformat(timespec="seconds"):
                    self._conn.execute("DELETE FROM sessions WHERE token_hash = ?", (self._hash(token),))
                    return None
                days = min(days, APP_SESSION_DAYS)
            new_expiry = min(now + timedelta(days=days), created + timedelta(days=SESSION_MAX_DAYS))
            if datetime.fromisoformat(row["expires_at"]) < new_expiry - timedelta(days=1):
                self._conn.execute(
                    "UPDATE sessions SET expires_at = ? WHERE token_hash = ?",
                    (new_expiry.isoformat(timespec="seconds"), self._hash(token)),
                )
        return row["profile_id"]

    def delete_session(self, token: str) -> None:
        if token:
            with self._lock, self._conn:
                self._conn.execute("DELETE FROM sessions WHERE token_hash = ?", (self._hash(token),))

    # ------------------------------------------------------------------ Geräte der mobilen App

    @staticmethod
    def _iso(moment: datetime) -> str:
        return moment.isoformat(timespec="seconds")

    def device_create(self, profile_id: str, name: str, platform: str, app_version: str, days: int) -> tuple[str, str]:
        """Neues Gerät anlegen. Gibt (Kennung, Token) zurück; gespeichert wird nur der Hash des Tokens."""
        _require(profile_id)
        device_id = secrets.token_hex(8)
        token = DEVICE_PREFIX + secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        keep = self._iso(now - timedelta(days=DEVICE_KEEP_DAYS))
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM devices WHERE COALESCE(revoked_at, expires_at) < ?", (keep,)
            )
            self._conn.execute(
                "INSERT INTO devices (id, profile_id, token_hash, name, platform, app_version, created_at, rotated_at, "
                "last_seen_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (device_id, profile_id, self._hash(token), name, platform, app_version, self._iso(now), self._iso(now),
                 self._iso(now), self._iso(min(now + timedelta(days=days), now + timedelta(days=DEVICE_MAX_DAYS)))),
            )
        return device_id, token

    def device_auth(self, token: str) -> dict[str, Any] | None:
        """Gerät zum Token, solange es gilt. Das vorherige Token gilt nur kurz nach einer Erneuerung (``DEVICE_GRACE_SECONDS``);
        wird es danach noch einmal gezeigt, gilt das als Diebstahl und das Gerät wird gesperrt."""
        if not token or not token.startswith(DEVICE_PREFIX) or len(token) > 200:
            return None
        now = datetime.now(timezone.utc)
        now_iso = self._iso(now)
        digest = self._hash(token)
        with self._lock, self._conn:
            row = self._conn.execute("SELECT * FROM devices WHERE token_hash = ?", (digest,)).fetchone()
            if row is None:
                row = self._conn.execute("SELECT * FROM devices WHERE prev_hash = ?", (digest,)).fetchone()
                if row is None:
                    return None
                if row["revoked_at"]:
                    return None
                if not row["prev_valid_until"] or row["prev_valid_until"] < now_iso:
                    self._conn.execute(
                        "UPDATE devices SET revoked_at = ?, revoked_reason = 'reuse' WHERE id = ?", (now_iso, row["id"])
                    )
                    self._conn.execute("DELETE FROM sessions WHERE device_id = ?", (row["id"],))
                    log.warning("App-Gerät %s gesperrt: ein bereits erneuertes Token wurde noch einmal verwendet", row["id"])
                    return None
            if row["revoked_at"]:
                return None
            created = datetime.fromisoformat(row["created_at"])
            if row["expires_at"] < now_iso or now - created > timedelta(days=DEVICE_MAX_DAYS):
                return None
            if row["last_seen_at"] < self._iso(now - timedelta(minutes=1)):
                self._conn.execute("UPDATE devices SET last_seen_at = ? WHERE id = ?", (now_iso, row["id"]))
        return {k: row[k] for k in ("id", "profile_id", "name", "platform", "app_version", "created_at", "rotated_at", "expires_at")}

    def device_rotate(self, device_id: str, days: int) -> tuple[str, str]:
        """Neues Token für das Gerät; das bisherige gilt noch ``DEVICE_GRACE_SECONDS``. Gibt (Token, Ablauf) zurück."""
        token = DEVICE_PREFIX + secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT token_hash, created_at FROM devices WHERE id = ? AND revoked_at IS NULL", (device_id,)
            ).fetchone()
            if row is None:
                raise KeyError(device_id)
            created = datetime.fromisoformat(row["created_at"])
            expires = self._iso(min(now + timedelta(days=days), created + timedelta(days=DEVICE_MAX_DAYS)))
            self._conn.execute(
                "UPDATE devices SET token_hash = ?, prev_hash = ?, prev_valid_until = ?, rotated_at = ?, last_seen_at = ?, "
                "expires_at = ? WHERE id = ?",
                (self._hash(token), row["token_hash"], self._iso(now + timedelta(seconds=DEVICE_GRACE_SECONDS)),
                 self._iso(now), self._iso(now), expires, device_id),
            )
        return token, expires

    def device_list(self, profile_id: str) -> list[dict[str, Any]]:
        _require(profile_id)
        now_iso = self._iso(datetime.now(timezone.utc))
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, platform, app_version, created_at, last_seen_at, expires_at, revoked_at, revoked_reason "
                "FROM devices WHERE profile_id = ? ORDER BY last_seen_at DESC", (profile_id,)
            ).fetchall()
        out = []
        for r in rows:
            status = "revoked" if r["revoked_at"] else "expired" if r["expires_at"] < now_iso else "active"
            out.append({
                "id": r["id"], "name": r["name"], "platform": r["platform"], "app_version": r["app_version"],
                "created_at": r["created_at"], "last_seen_at": r["last_seen_at"], "expires_at": r["expires_at"],
                "status": status, "reason": r["revoked_reason"] if r["revoked_at"] else "",
            })
        return out

    def device_active(self, device_id: str, profile_id: str) -> bool:
        """Gilt das Gerät noch (nicht gesperrt, nicht abgelaufen) und gehört es dieser Person?"""
        now = datetime.now(timezone.utc)
        with self._lock:
            row = self._conn.execute(
                "SELECT created_at, expires_at, revoked_at FROM devices WHERE id = ? AND profile_id = ?", (device_id, profile_id)
            ).fetchone()
        if row is None or row["revoked_at"] or row["expires_at"] < self._iso(now):
            return False
        return now - datetime.fromisoformat(row["created_at"]) <= timedelta(days=DEVICE_MAX_DAYS)

    def device_revoke(self, profile_id: str, device_id: str) -> bool:
        """Gerät der Person entfernen (und alle seine Sitzungen). Nur eigene Geräte."""
        _require(profile_id)
        with self._lock, self._conn:
            gone = self._conn.execute(
                "DELETE FROM devices WHERE id = ? AND profile_id = ?", (device_id, profile_id)
            ).rowcount
            if gone:
                self._conn.execute("DELETE FROM sessions WHERE device_id = ?", (device_id,))
        return bool(gone)

    def device_revoke_all(self, profile_id: str) -> int:
        _require(profile_id)
        with self._lock, self._conn:
            ids = [r["id"] for r in self._conn.execute("SELECT id FROM devices WHERE profile_id = ?", (profile_id,))]
            for device_id in ids:
                self._conn.execute("DELETE FROM sessions WHERE device_id = ?", (device_id,))
            self._conn.execute("DELETE FROM devices WHERE profile_id = ?", (profile_id,))
        return len(ids)

    # ------------------------------------------------------------------ Chats

    def _owns_project(self, profile_id: str, project_id: str) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM projects WHERE id = ? AND profile_id = ?", (project_id, profile_id)
        ).fetchone() is not None

    def create_chat(
        self, profile_id: str, title: str = "Neuer Chat", project_id: str | None = None, schedule_id: str = "", kind: str = ""
    ) -> dict[str, Any] | None:
        """Neuen Chat anlegen. None, wenn das Projekt nicht zu diesem Profil gehört."""
        _require(profile_id)
        chat_id = uuid.uuid4().hex
        now = _now()
        with self._lock, self._conn:
            if project_id is not None and not self._owns_project(profile_id, project_id):
                return None
            self._conn.execute(
                "INSERT INTO chats (id, profile_id, title, created_at, updated_at, project_id, schedule_id, kind) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (chat_id, profile_id, title, now, now, project_id, schedule_id, kind),
            )
        return {
            "id": chat_id, "title": title, "created_at": now, "updated_at": now,
            "pinned": False, "archived": False, "project_id": project_id, "unread": False, "model": "", "style_id": "", "schedule_id": schedule_id, "kind": kind, "imported": False,
        }

    def list_chats(self, profile_id: str, kind: str = "") -> list[dict[str, Any]]:
        """Chats der Person, neueste zuerst. Sprachgespräche (``kind='voice'``) stehen nicht in der normalen Liste."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT {CHAT_FIELDS} FROM chats "
                "WHERE profile_id = ? AND kind = ? ORDER BY updated_at DESC, created_at DESC",
                (profile_id, kind),
            ).fetchall()
        return [_chat(r) for r in rows]

    def set_chat_kind(self, profile_id: str, chat_id: str, kind: str) -> bool:
        """Art eines Chats ändern ('' = normaler Chat in der Liste, 'voice' = Sprachgespräch)."""
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("UPDATE chats SET kind = ? WHERE id = ? AND profile_id = ?", (kind, chat_id, profile_id))
        return cur.rowcount == 1

    def incognito_sweep(self, idle_minutes: int) -> int:
        """Inkognito-Chats löschen, die seit ``idle_minutes`` Minuten unberührt sind (0 = alle, z. B. beim Start und Beenden)."""
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=max(0, idle_minutes))).isoformat(timespec="seconds")
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, profile_id FROM chats WHERE kind = 'incognito' AND (? <= 0 OR updated_at < ?)", (idle_minutes, cutoff)
            ).fetchall()
        return sum(1 for row in rows if self.delete_chat(row["profile_id"], row["id"]))

    def voice_sweep(self, days: int) -> int:
        """Sprachgespräche außerhalb eines Chats löschen, die seit ``days`` Tagen unverändert sind (angepinnte bleiben)."""
        if days <= 0:
            return 0
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, profile_id FROM chats WHERE kind = 'voice' AND pinned_at IS NULL AND updated_at < ?", (cutoff,)
            ).fetchall()
        return sum(1 for row in rows if self.delete_chat(row["profile_id"], row["id"]))

    def search_chats(self, profile_id: str, query: str, limit: int = 30) -> list[dict[str, Any]]:
        """Chats der Person, in denen alle Suchwörter vorkommen (im Titel oder in den Nachrichten), neueste zuerst.

        Ohne Beachtung von Groß-/Kleinschreibung und Umlautpunkten. Je Treffer ein Ausschnitt mit den Stellen zum Hervorheben.
        """
        _require(profile_id)
        terms = []
        for word in fold(query).split():
            if word not in terms:
                terms.append(word)
        terms = terms[:6]
        if not terms:
            return []
        clauses = " AND ".join(
            "(instr(fold(c.title), ?) > 0 OR EXISTS (SELECT 1 FROM messages m WHERE m.chat_id = c.id AND m.profile_id = c.profile_id "
            "AND instr(fold(m.content), ?) > 0))"
            for _ in terms
        )
        params: list[Any] = [profile_id]
        for term in terms:
            params += [term, term]
        with self._lock:
            chats = self._conn.execute(
                f"SELECT c.id, c.title, c.updated_at, c.project_id, c.schedule_id, c.archived_at, c.imported FROM chats c WHERE c.profile_id = ? AND c.kind = '' AND {clauses} "
                "ORDER BY c.updated_at DESC, c.created_at DESC LIMIT ?",
                (*params, max(1, min(limit, 100))),
            ).fetchall()
            found = []
            for chat in chats:
                texts = [r["content"] for r in self._conn.execute(
                    "SELECT content FROM messages WHERE chat_id = ? AND profile_id = ? ORDER BY id", (chat["id"], profile_id)
                )]
                found.append((chat, texts))
        return [
            {"chat_id": chat["id"], "title": chat["title"], "updated_at": chat["updated_at"],
             "project_id": chat["project_id"], "schedule_id": chat["schedule_id"],
             "archived": chat["archived_at"] is not None, "imported": bool(chat["imported"]), **_snippet(texts, terms)}
            for chat, texts in found
        ]

    def get_chat(self, profile_id: str, chat_id: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                f"SELECT {CHAT_FIELDS} FROM chats WHERE id = ? AND profile_id = ?",
                (chat_id, profile_id),
            ).fetchone()
        return _chat(row) if row else None

    # ------------------------------------------------- Chatwissen im Projekt

    def project_chats(self, profile_id: str, project_id: str, exclude: str = "", limit: int = 40) -> list[dict[str, Any]]:
        """Die anderen Chats eines Projekts (neueste zuerst) mit Kurzfassung: Zusammenfassung des Verlaufs, sonst der Anfang der ersten Frage."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT c.id, c.title, c.updated_at, c.summary, "
                "(SELECT COUNT(*) FROM messages m WHERE m.chat_id = c.id AND m.profile_id = c.profile_id) AS messages, "
                "(SELECT content FROM messages m WHERE m.chat_id = c.id AND m.profile_id = c.profile_id AND m.role = 'user' ORDER BY m.id LIMIT 1) AS first "
                "FROM chats c WHERE c.profile_id = ? AND c.project_id = ? AND c.kind = '' AND c.id <> ? "
                "ORDER BY c.updated_at DESC, c.created_at DESC LIMIT ?",
                (profile_id, project_id, exclude, max(1, min(limit, 200))),
            ).fetchall()
        out = []
        for r in rows:
            text = " ".join((r["summary"] or r["first"] or "").split())
            out.append({"id": r["id"], "title": r["title"], "updated_at": r["updated_at"], "messages": r["messages"], "brief": text[:160] + ("…" if len(text) > 160 else "")})
        return out

    def project_chat_search(self, profile_id: str, project_id: str, query: str, exclude: str = "", limit: int = 8) -> list[dict[str, Any]]:
        """Suche in den anderen Chats eines Projekts (alle Suchwörter, ohne Groß-/Kleinschreibung und Umlautpunkte)."""
        found = self.search_chats(profile_id, query, limit=100)
        return [h for h in found if h.get("project_id") == project_id and h["chat_id"] != exclude][: max(1, min(limit, 20))]

    def has_other_chats(self, profile_id: str, exclude: str = "") -> bool:
        """Hat die Person weitere Chats mit Nachrichten (ohne Inkognito und Sprachgespräche)?"""
        _require(profile_id)
        with self._lock:
            return self._conn.execute(
                "SELECT 1 FROM chats c WHERE c.profile_id = ? AND c.kind = '' AND c.id <> ? "
                "AND EXISTS (SELECT 1 FROM messages m WHERE m.chat_id = c.id AND m.profile_id = c.profile_id) LIMIT 1",
                (profile_id, exclude),
            ).fetchone() is not None

    def project_chat_read(self, profile_id: str, project_id: str | None, wanted: str, exclude: str = "") -> dict[str, Any] | None:
        """Ein Chat des Projekts (``project_id=None``: irgendein Chat der Person): ``wanted`` ist die ID (ein eindeutiger Anfang
        genügt) oder ein Stück des Titels. ``None``, wenn es keinen eindeutigen Treffer gibt."""
        _require(profile_id)
        key = fold(wanted).strip()
        if not key:
            return None
        with self._lock:
            chats = self._conn.execute(
                "SELECT id, title, summary, summary_upto, updated_at, imported FROM chats WHERE profile_id = ? AND kind = '' AND id <> ?"
                + ("" if project_id is None else " AND project_id = ?"),
                (profile_id, exclude) if project_id is None else (profile_id, exclude, project_id),
            ).fetchall()
        exact = [c for c in chats if c["id"] == wanted.strip() or c["id"].startswith(wanted.strip().lower())] if len(wanted.strip()) >= 4 else []
        hits = exact or [c for c in chats if fold(c["title"]) == key] or [c for c in chats if key in fold(c["title"])]
        if len(hits) != 1:
            return {"ambiguous": [{"id": c["id"], "title": c["title"]} for c in hits[:8]]} if hits else None
        chat = hits[0]
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, role, content, created_at FROM messages WHERE chat_id = ? AND profile_id = ? ORDER BY id", (chat["id"], profile_id)
            ).fetchall()
        return {"id": chat["id"], "title": chat["title"], "updated_at": chat["updated_at"], "summary": chat["summary"], "summary_upto": chat["summary_upto"],
                "imported": bool(chat["imported"]),
                "messages": [dict(r) for r in rows]}

    def set_chat_model(self, profile_id: str, chat_id: str, model: str) -> bool:
        """Gewähltes Modell eines Chats merken ('' = wieder das Standard-Modell). Ändert weder Titel noch Reihenfolge."""
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("UPDATE chats SET model = ? WHERE id = ? AND profile_id = ?", (model, chat_id, profile_id))
        return cur.rowcount == 1

    # -------------------------------------------------------- Geplante Aufgaben

    def schedule_create(self, profile_id: str, fields: dict[str, Any], next_run: int | None) -> dict[str, Any] | None:
        """Aufgabe anlegen. ``None``, wenn die Person schon ``SCHEDULE_LIMIT`` Aufgaben hat."""
        _require(profile_id)
        sid = uuid.uuid4().hex
        with self._lock, self._conn:
            count = self._conn.execute("SELECT COUNT(*) FROM schedules WHERE profile_id = ?", (profile_id,)).fetchone()[0]
            if count >= SCHEDULE_LIMIT:
                return None
            self._conn.execute(
                "INSERT INTO schedules (id, profile_id, name, prompt, freq, at_time, days, enabled, model, web, notify, next_run, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (sid, profile_id, fields["name"], fields["prompt"], fields["freq"], fields["at_time"], fields["days"],
                 1 if fields.get("enabled", True) else 0, fields.get("model", ""), 1 if fields.get("web", True) else 0,
                 fields.get("notify", "chat"), next_run, _now()),
            )
        return self.schedule_get(profile_id, sid)

    def schedule_list(self, profile_id: str) -> list[dict[str, Any]]:
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT {SCHEDULE_FIELDS} FROM schedules WHERE profile_id = ? ORDER BY created_at, id", (profile_id,)
            ).fetchall()
        return [_schedule(r) for r in rows]

    def schedule_get(self, profile_id: str, schedule_id: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                f"SELECT {SCHEDULE_FIELDS} FROM schedules WHERE id = ? AND profile_id = ?", (schedule_id, profile_id)
            ).fetchone()
        return _schedule(row) if row else None

    def schedule_update(self, profile_id: str, schedule_id: str, fields: dict[str, Any], next_run: int | None) -> dict[str, Any] | None:
        """Felder ändern (nur die übergebenen) und den nächsten Zeitpunkt neu setzen."""
        _require(profile_id)
        allowed = {"name", "prompt", "freq", "at_time", "days", "enabled", "model", "web", "notify"}
        sets, values = ["next_run = ?"], [next_run]
        for key, value in fields.items():
            if key not in allowed:
                continue
            sets.append(f"{key} = ?")
            values.append(int(value) if key in ("enabled", "web") else value)
        with self._lock, self._conn:
            cur = self._conn.execute(
                f"UPDATE schedules SET {', '.join(sets)} WHERE id = ? AND profile_id = ?", (*values, schedule_id, profile_id)
            )
        return self.schedule_get(profile_id, schedule_id) if cur.rowcount == 1 else None

    def schedule_delete(self, profile_id: str, schedule_id: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM schedules WHERE id = ? AND profile_id = ?", (schedule_id, profile_id))
        return cur.rowcount == 1

    def schedule_due(self, now: int) -> list[dict[str, Any]]:
        """Alle fälligen Aufgaben (aktiv und ``next_run`` erreicht), mit der Person; die ältesten zuerst."""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT profile_id, {SCHEDULE_FIELDS} FROM schedules WHERE enabled = 1 AND next_run IS NOT NULL AND next_run <= ? "
                "ORDER BY next_run, id",
                (now,),
            ).fetchall()
        return [{**_schedule(r), "profile_id": r["profile_id"]} for r in rows]

    def schedule_claim(self, schedule_id: str, due: int, next_run: int | None) -> bool:
        """Fällige Ausführung übernehmen und gleich den nächsten Zeitpunkt setzen (einmalige Aufgaben werden damit ausgeschaltet).

        Gelingt nur, wenn ``next_run`` noch der erwartete Wert ist; so läuft nichts doppelt und ein Absturz mitten im Lauf
        wiederholt die Aufgabe nicht in Endlosschleife.
        """
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE schedules SET next_run = ?, enabled = CASE WHEN ? IS NULL THEN 0 ELSE enabled END "
                "WHERE id = ? AND enabled = 1 AND next_run = ?",
                (next_run, next_run, schedule_id, due),
            )
        return cur.rowcount == 1

    def schedule_record(self, schedule_id: str, *, status: str, note: str = "", chat_id: str = "", ran: bool = True) -> None:
        """Ergebnis des letzten Laufs festhalten (``ran``: wirklich gelaufen, zählt hoch)."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE schedules SET last_run = ?, last_status = ?, last_note = ?, last_chat_id = CASE WHEN ? != '' THEN ? ELSE last_chat_id END, "
                "runs = runs + ? WHERE id = ?",
                (int(datetime.now().timestamp()), status, note[:300], chat_id, chat_id, 1 if ran else 0, schedule_id),
            )

    def schedule_enabled(self) -> list[tuple[str, dict[str, Any]]]:
        """Alle eingeschalteten Aufgaben mit der Person (zum Neuberechnen der Zeitpunkte)."""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT profile_id, {SCHEDULE_FIELDS} FROM schedules WHERE enabled = 1 AND next_run IS NOT NULL"
            ).fetchall()
        return [(r["profile_id"], _schedule(r)) for r in rows]

    def schedule_set_next(self, schedule_id: str, next_run: int | None) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE schedules SET next_run = ? WHERE id = ?", (next_run, schedule_id))

    def rename_chat(self, profile_id: str, chat_id: str, title: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE chats SET title = ? WHERE id = ? AND profile_id = ?",
                (title, chat_id, profile_id),
            )
        return cur.rowcount == 1

    def replace_title_if(self, profile_id: str, chat_id: str, expected: str, title: str) -> bool:
        """Titel nur ersetzen, wenn er noch dem automatisch erzeugten Wert entspricht (nie einen eigenen überschreiben)."""
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE chats SET title = ? WHERE id = ? AND profile_id = ? AND title = ?",
                (title, chat_id, profile_id, expected),
            )
        return cur.rowcount == 1

    def set_chat_unread(self, profile_id: str, chat_id: str, unread: bool) -> bool:
        """Lesestatus setzen; ändert weder Titel noch Reihenfolge (``updated_at`` bleibt)."""
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE chats SET unread = ? WHERE id = ? AND profile_id = ?",
                (1 if unread else 0, chat_id, profile_id),
            )
        return cur.rowcount == 1

    def set_chat_pinned(self, profile_id: str, chat_id: str, pinned: bool) -> bool:
        """Anpinnen holt den Chat aus dem Archiv (beides zugleich gibt es nicht)."""
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE chats SET pinned_at = ?, archived_at = CASE WHEN ? THEN NULL ELSE archived_at END "
                "WHERE id = ? AND profile_id = ?",
                (_now() if pinned else None, 1 if pinned else 0, chat_id, profile_id),
            )
        return cur.rowcount == 1

    def set_chat_archived(self, profile_id: str, chat_id: str, archived: bool) -> bool:
        """Chat archivieren (nimmt zugleich die Anheftung weg) oder aus dem Archiv holen."""
        _require(profile_id)
        with self._lock, self._conn:
            if archived:
                cur = self._conn.execute(
                    "UPDATE chats SET archived_at = COALESCE(archived_at, ?), pinned_at = NULL WHERE id = ? AND profile_id = ?",
                    (_now(), chat_id, profile_id),
                )
            else:
                cur = self._conn.execute(
                    "UPDATE chats SET archived_at = NULL WHERE id = ? AND profile_id = ?", (chat_id, profile_id)
                )
        return cur.rowcount == 1

    def chat_context(self, profile_id: str, chat_id: str) -> dict[str, list[dict[str, Any]]]:
        """Notizen und Gedächtniseinträge im Projekt des Chats, die die KI in diesem Chat angelegt hat (nur Text, keine Dateien)."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT project_id FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)).fetchone()
            project_id = row["project_id"] if row else None
            if not project_id:
                return {"notes": [], "memories": []}
            notes = self._conn.execute(
                "SELECT id, name FROM knowledge WHERE project_id = ? AND profile_id = ? AND chat_id = ? AND file_id IS NULL ORDER BY name",
                (project_id, profile_id, chat_id),
            ).fetchall()
            memories = self._conn.execute(
                "SELECT id, topic FROM project_memories WHERE project_id = ? AND profile_id = ? AND chat_id = ? ORDER BY topic COLLATE NOCASE",
                (project_id, profile_id, chat_id),
            ).fetchall()
        return {"notes": [dict(r) for r in notes], "memories": [dict(r) for r in memories]}

    def take_chat_context(self, profile_id: str, chat_id: str, source_project: str, target_project: str, mode: str) -> dict[str, int]:
        """Notizen und Gedächtniseinträge des Chats in ein anderes Projekt verschieben (``move``) oder kopieren (``copy``).

        Gleicher Name oder gleiches Thema im Ziel: Der vorhandene Eintrag bleibt unverändert, der mitgenommene bekommt „ (2)“, „ (3)“ …
        """
        _require(profile_id)
        if mode not in ("move", "copy"):
            raise ValueError("mode muss move oder copy sein")
        counts = {"notes": 0, "memories": 0}
        now = _now()
        with self._lock, self._conn:
            if not (self._owns_project_locked(profile_id, source_project) and self._owns_project_locked(profile_id, target_project)):
                return counts
            taken = {r["name"] for r in self._conn.execute("SELECT name FROM knowledge WHERE project_id = ?", (target_project,))}
            for row in self._conn.execute(
                "SELECT id, name, content, origin FROM knowledge WHERE project_id = ? AND profile_id = ? AND chat_id = ? AND file_id IS NULL ORDER BY name",
                (source_project, profile_id, chat_id),
            ).fetchall():
                name = _free_name(row["name"], taken, split_ext=True)
                taken.add(name)
                if mode == "move":
                    self._conn.execute("UPDATE knowledge SET project_id = ?, name = ?, updated_at = ? WHERE id = ?", (target_project, name, now, row["id"]))
                else:
                    self._conn.execute(
                        "INSERT INTO knowledge (profile_id, project_id, name, content, created_at, updated_at, origin, chat_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (profile_id, target_project, name, row["content"], now, now, row["origin"], chat_id),
                    )
                counts["notes"] += 1
            topics = {r["topic"] for r in self._conn.execute("SELECT topic FROM project_memories WHERE project_id = ?", (target_project,))}
            for row in self._conn.execute(
                "SELECT id, topic, content, author, origin FROM project_memories WHERE project_id = ? AND profile_id = ? AND chat_id = ? ORDER BY topic COLLATE NOCASE",
                (source_project, profile_id, chat_id),
            ).fetchall():
                topic = _free_name(row["topic"], topics, split_ext=False)
                topics.add(topic)
                if mode == "move":
                    self._conn.execute("UPDATE project_memories SET project_id = ?, topic = ?, updated_at = ? WHERE id = ?", (target_project, topic, now, row["id"]))
                else:
                    self._conn.execute(
                        "INSERT INTO project_memories (profile_id, project_id, topic, content, author, origin, created_at, updated_at, chat_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (profile_id, target_project, topic, row["content"], row["author"], row["origin"], now, now, chat_id),
                    )
                counts["memories"] += 1
        return counts

    def move_chat(self, profile_id: str, chat_id: str, project_id: str | None) -> bool:
        """Chat in ein Projekt legen (oder mit None herausnehmen). False, wenn Chat oder Projekt nicht passen."""
        _require(profile_id)
        with self._lock, self._conn:
            if project_id is not None and not self._owns_project(profile_id, project_id):
                return False
            cur = self._conn.execute(
                "UPDATE chats SET project_id = ? WHERE id = ? AND profile_id = ?",
                (project_id, chat_id, profile_id),
            )
        return cur.rowcount == 1

    def delete_chat(self, profile_id: str, chat_id: str) -> bool:
        _require(profile_id)
        with self._lock:
            files = [r["id"] for r in self._conn.execute("SELECT id FROM outfiles WHERE chat_id = ? AND profile_id = ?", (chat_id, profile_id))]
            with self._conn:
                cur = self._conn.execute(
                    "DELETE FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)
                )
        if cur.rowcount == 1:
            for file_id in files:  # Dateien des Chats gehen mit ihm
                self._outfile_path(file_id).unlink(missing_ok=True)
        return cur.rowcount == 1

    def delete_all_chats(self, profile_id: str) -> int:
        """Alle Chats der Person samt Nachrichten und erzeugten Dateien löschen; Projekte, Gedächtnis und Aufgaben bleiben."""
        _require(profile_id)
        with self._lock:
            files = [r["id"] for r in self._conn.execute("SELECT id FROM outfiles WHERE profile_id = ?", (profile_id,))]
            with self._conn:
                cur = self._conn.execute("DELETE FROM chats WHERE profile_id = ?", (profile_id,))
        for file_id in files:
            self._outfile_path(file_id).unlink(missing_ok=True)
        return cur.rowcount

    # ---------------------------------------------------------------- Projekte

    def create_project(self, profile_id: str, name: str) -> dict[str, Any]:
        _require(profile_id)
        project_id = uuid.uuid4().hex
        now = _now()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO projects (id, profile_id, name, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (project_id, profile_id, name, now, now),
            )
        return {
            "id": project_id, "name": name, "pinned": False, "instructions": "", "description": "", "created_at": now, "updated_at": now,
        }

    def list_projects(self, profile_id: str) -> list[dict[str, Any]]:
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, pinned_at, instructions, description, created_at, updated_at, "
                "(SELECT COUNT(*) FROM knowledge k WHERE k.project_id = projects.id) AS knowledge FROM projects "
                "WHERE profile_id = ? ORDER BY name COLLATE NOCASE",
                (profile_id,),
            ).fetchall()
        return [_project(r) for r in rows]

    def get_project(self, profile_id: str, project_id: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT id, name, pinned_at, instructions, description, created_at, updated_at, "
                "(SELECT COUNT(*) FROM knowledge k WHERE k.project_id = projects.id) AS knowledge FROM projects WHERE id = ? AND profile_id = ?",
                (project_id, profile_id),
            ).fetchone()
        return _project(row) if row else None

    def rename_project(self, profile_id: str, project_id: str, name: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE projects SET name = ?, updated_at = ? WHERE id = ? AND profile_id = ?",
                (name, _now(), project_id, profile_id),
            )
        return cur.rowcount == 1

    def set_project_pinned(self, profile_id: str, project_id: str, pinned: bool) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE projects SET pinned_at = ? WHERE id = ? AND profile_id = ?",
                (_now() if pinned else None, project_id, profile_id),
            )
        return cur.rowcount == 1

    def set_project_instructions(self, profile_id: str, project_id: str, instructions: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE projects SET instructions = ?, updated_at = ? WHERE id = ? AND profile_id = ?",
                (instructions[:INSTRUCTIONS_MAX], _now(), project_id, profile_id),
            )
        return cur.rowcount == 1

    def set_project_description(self, profile_id: str, project_id: str, description: str) -> bool:
        _require(profile_id)
        text = " ".join(description.split())[:DESCRIPTION_MAX]
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE projects SET description = ?, updated_at = ? WHERE id = ? AND profile_id = ?",
                (text, _now(), project_id, profile_id),
            )
        return cur.rowcount == 1

    def chat_instructions(self, profile_id: str, chat_id: str) -> str:
        """Anweisungen des Projekts, in dem der Chat liegt (leer, wenn kein Projekt oder keine Anweisungen)."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT p.instructions FROM chats c JOIN projects p ON p.id = c.project_id AND p.profile_id = c.profile_id "
                "WHERE c.id = ? AND c.profile_id = ?",
                (chat_id, profile_id),
            ).fetchone()
        return row["instructions"] if row else ""

    def delete_project(self, profile_id: str, project_id: str) -> bool:
        """Projekt löschen. Die Chats bleiben erhalten und liegen danach ohne Projekt in der Liste."""
        _require(profile_id)
        with self._lock:
            files = [r["file_id"] for r in self._conn.execute(
                "SELECT file_id FROM knowledge WHERE project_id = ? AND profile_id = ? AND file_id IS NOT NULL", (project_id, profile_id))]
            with self._conn:
                self._conn.execute(
                    "UPDATE chats SET project_id = NULL WHERE project_id = ? AND profile_id = ?",
                    (project_id, profile_id),
                )
                cur = self._conn.execute(
                    "DELETE FROM projects WHERE id = ? AND profile_id = ?", (project_id, profile_id)
                )
        if cur.rowcount == 1:
            for file_id in files:
                self._pfile_path(file_id).unlink(missing_ok=True)
        return cur.rowcount == 1

    # ------------------------------------------------------------ Projektkontext

    def add_knowledge(
        self, profile_id: str, project_id: str, name: str, content: str, *, data: bytes | None = None, mime: str = "", origin: str = "upload", chat_id: str = ""
    ) -> dict[str, Any] | None:
        """Datei zum Kontext eines Projekts hinzufügen; gleicher Name ersetzt die alte Fassung.

        Mit ``data`` bleibt das Original erhalten (``content`` ist dann der durchsuchbare Text oder ein Platzhalter).
        """
        _require(profile_id)
        now = _now()
        file_id = uuid.uuid4().hex if data is not None else None
        old_file = None
        with self._lock:
            with self._conn:
                owned = self._conn.execute(
                    "SELECT 1 FROM projects WHERE id = ? AND profile_id = ?", (project_id, profile_id)
                ).fetchone()
                if not owned:
                    return None
                previous = self._conn.execute("SELECT file_id FROM knowledge WHERE project_id = ? AND name = ?", (project_id, name)).fetchone()
                old_file = previous["file_id"] if previous else None
                if data is not None:
                    self.pfiles_dir.mkdir(parents=True, exist_ok=True)
                    target = self._pfile_path(file_id)
                    partial = target.with_name(file_id + ".part")
                    partial.write_bytes(data)
                    os.replace(partial, target)
                try:
                    self._conn.execute(
                        "INSERT INTO knowledge (profile_id, project_id, name, content, created_at, updated_at, file_id, file_size, mime, origin, chat_id) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(project_id, name) DO UPDATE SET content = excluded.content, updated_at = excluded.updated_at, "
                        "file_id = excluded.file_id, file_size = excluded.file_size, mime = excluded.mime, origin = excluded.origin, chat_id = excluded.chat_id",
                        (profile_id, project_id, name, content, now, now, file_id, len(data) if data is not None else 0, mime, origin if data is not None else "upload", chat_id or None),
                    )
                except sqlite3.Error:
                    if file_id:
                        self._pfile_path(file_id).unlink(missing_ok=True)
                    raise
            row = self._conn.execute(
                "SELECT id, name, length(content) AS size, updated_at FROM knowledge WHERE project_id = ? AND name = ?",
                (project_id, name),
            ).fetchone()
        if old_file:
            self._pfile_path(old_file).unlink(missing_ok=True)
        return dict(row)

    def _pfile_path(self, file_id: str) -> Path:
        if not _FILE_ID.fullmatch(file_id or ""):
            raise ValueError("ungültige Dateikennung")
        root = os.path.normpath(str(self.pfiles_dir))
        full = os.path.normpath(os.path.join(root, file_id))
        if not full.startswith(root + os.sep):
            raise ValueError("ungültige Dateikennung")
        return Path(full)

    def knowledge_entry(self, profile_id: str, project_id: str, name: str) -> dict[str, Any] | None:
        """Angaben zu einer Datei des Projektkontexts (ohne Text), ohne Beachtung der Groß-/Kleinschreibung."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT id, name, length(content) AS size, file_id, file_size, mime, origin FROM knowledge "
                "WHERE project_id = ? AND profile_id = ? AND name = ? COLLATE NOCASE",
                (project_id, profile_id, name),
            ).fetchone()
        return dict(row) if row else None

    def project_file_bytes_total(self, profile_id: str, project_id: str) -> int:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT COALESCE(SUM(file_size), 0) AS n FROM knowledge WHERE project_id = ? AND profile_id = ?", (project_id, profile_id)
            ).fetchone()
        return int(row["n"])

    def knowledge_file_open(self, profile_id: str, project_id: str, knowledge_id: int) -> tuple[dict[str, Any], Path] | None:
        """Original einer Projektdatei zum Herunterladen (nur für den Besitzer des Projekts)."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT name, mime, file_id FROM knowledge WHERE id = ? AND project_id = ? AND profile_id = ? AND file_id IS NOT NULL",
                (knowledge_id, project_id, profile_id),
            ).fetchone()
        if not row:
            return None
        path = self._pfile_path(row["file_id"])
        return (dict(row), path) if path.is_file() else None

    def list_knowledge(self, profile_id: str, project_id: str) -> list[dict[str, Any]] | None:
        """Dateien des Projektkontexts (ohne Inhalt); ``None``, wenn das Projekt nicht dem Profil gehört."""
        _require(profile_id)
        with self._lock:
            owned = self._conn.execute(
                "SELECT 1 FROM projects WHERE id = ? AND profile_id = ?", (project_id, profile_id)
            ).fetchone()
            if not owned:
                return None
            rows = self._conn.execute(
                "SELECT id, name, length(content) AS size, updated_at, file_id IS NOT NULL AS has_file, file_size, mime, origin FROM knowledge "
                "WHERE project_id = ? AND profile_id = ? ORDER BY name COLLATE NOCASE",
                (project_id, profile_id),
            ).fetchall()
        return [{**dict(r), "has_file": bool(r["has_file"])} for r in rows]

    def knowledge_totals(self, profile_id: str, project_id: str) -> tuple[int, int]:
        """(Anzahl Dateien, Zeichen insgesamt) des Projektkontexts."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n, COALESCE(SUM(length(content)), 0) AS chars FROM knowledge WHERE project_id = ? AND profile_id = ?",
                (project_id, profile_id),
            ).fetchone()
        return row["n"], row["chars"]

    def knowledge_texts(self, profile_id: str, project_id: str) -> list[tuple[str, str]]:
        """(Name, Inhalt) aller Dateien des Projektkontexts, für die Suche."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT name, content FROM knowledge WHERE project_id = ? AND profile_id = ? ORDER BY name COLLATE NOCASE",
                (project_id, profile_id),
            ).fetchall()
        return [(r["name"], r["content"]) for r in rows]

    def get_knowledge(self, profile_id: str, project_id: str, name: str) -> str | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT content FROM knowledge WHERE project_id = ? AND profile_id = ? AND name = ? COLLATE NOCASE",
                (project_id, profile_id, name),
            ).fetchone()
        return row["content"] if row else None

    def knowledge_notes(self, profile_id: str, project_id: str, head: int = 600) -> list[dict[str, Any]]:
        """Notizen, die die KI selbst im Ordner ``KI/`` führt (ohne gespeichertes Original): Name, Größe, Stand und Anfang des Textes.

        Daraus entsteht das Verzeichnis in der Systemanweisung (mit einem Satz je Notiz), ohne alle Texte zu laden.
        """
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, length(content) AS size, updated_at, substr(content, 1, ?) AS head FROM knowledge "
                "WHERE project_id = ? AND profile_id = ? AND file_id IS NULL AND name LIKE 'KI/%' ESCAPE '\\' "
                "ORDER BY updated_at DESC, name COLLATE NOCASE",
                (head, project_id, profile_id),
            ).fetchall()
        return [dict(r) for r in rows]

    def knowledge_text(self, profile_id: str, project_id: str, knowledge_id: int, limit: int = 0) -> dict[str, Any] | None:
        """Eine Datei des Kontexts mit Text (für die Ansicht in der Oberfläche); ``None``, wenn es sie nicht gibt oder sie nicht gehört."""
        _require(profile_id)
        cut = f"substr(content, 1, {int(limit)})" if limit > 0 else "content"
        with self._lock:
            row = self._conn.execute(
                f"SELECT id, name, {cut} AS content, length(content) AS size, updated_at, file_id IS NOT NULL AS has_file, mime FROM knowledge "
                "WHERE id = ? AND project_id = ? AND profile_id = ?",
                (knowledge_id, project_id, profile_id),
            ).fetchone()
        return {**dict(row), "has_file": bool(row["has_file"])} if row else None

    def knowledge_set_text(self, profile_id: str, project_id: str, knowledge_id: int, content: str) -> dict[str, Any] | None:
        """Text einer Datei ohne gespeichertes Original ersetzen (Bearbeiten in der Oberfläche); ``None``, wenn es sie nicht gibt oder sie ein Original hat."""
        _require(profile_id)
        now = _now()
        with self._lock:
            with self._conn:
                cur = self._conn.execute(
                    "UPDATE knowledge SET content = ?, updated_at = ? WHERE id = ? AND project_id = ? AND profile_id = ? AND file_id IS NULL",
                    (content, now, knowledge_id, project_id, profile_id),
                )
            if cur.rowcount != 1:
                return None
        return {"id": knowledge_id, "size": len(content), "updated_at": now}

    def delete_knowledge(self, profile_id: str, project_id: str, knowledge_id: int) -> bool:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT file_id FROM knowledge WHERE id = ? AND project_id = ? AND profile_id = ?", (knowledge_id, project_id, profile_id)
            ).fetchone()
            with self._conn:
                cur = self._conn.execute(
                    "DELETE FROM knowledge WHERE id = ? AND project_id = ? AND profile_id = ?",
                    (knowledge_id, project_id, profile_id),
                )
        if cur.rowcount == 1 and row and row["file_id"]:
            self._pfile_path(row["file_id"]).unlink(missing_ok=True)
        return cur.rowcount == 1

    # ------------------------------------------------------------------ Konnektoren

    _CONNECTOR_COLS = (
        "id", "scope", "owner", "name", "description", "url", "auth", "mode", "client_id", "client_secret", "scopes", "extra",
        "shared_secret", "local_ok", "catalog_id", "created_by", "created_at", "updated_at",
    )

    def connector_list(self, profile_id: str) -> list[dict[str, Any]]:
        """Globale und eigene private Konnektoren mit dem Konto dieser Person (Felder ``acc_*``)."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT c.*, a.secret AS acc_secret, a.status AS acc_status, a.message AS acc_message, a.enabled AS acc_enabled, "
                "a.tools AS acc_tools, a.tool_state AS acc_tool_state, a.tools_at AS acc_tools_at, a.connected_at AS acc_connected_at, "
                "(a.connector_id IS NOT NULL) AS acc_exists, "
                "(SELECT rev FROM connector_icons i WHERE i.connector_id = c.id) AS icon_rev "
                "FROM connectors c LEFT JOIN connector_accounts a ON a.connector_id = c.id AND a.profile_id = ? "
                "WHERE c.scope = 'global' OR c.owner = ? ORDER BY c.scope DESC, lower(c.name)",
                (profile_id, profile_id),
            ).fetchall()
        return [dict(r) for r in rows]

    def connector_get(self, connector_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM connectors WHERE id = ?", (connector_id,)).fetchone()
        return dict(row) if row else None

    def connector_name_taken(self, scope: str, owner: str, name: str, *, except_id: int = 0) -> bool:
        with self._lock:
            return bool(self._conn.execute(
                "SELECT 1 FROM connectors WHERE scope = ? AND owner = ? AND lower(name) = lower(?) AND id != ?", (scope, owner, name, except_id)
            ).fetchone())

    def connector_count(self, owner: str) -> int:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) AS n FROM connectors WHERE owner = ?", (owner,)).fetchone()["n"]

    def connector_save(self, fields: dict[str, Any], connector_id: int | None = None) -> dict[str, Any]:
        """Anlegen (``connector_id`` leer) oder ändern. Unbekannte Felder werden abgelehnt."""
        allowed = set(self._CONNECTOR_COLS) - {"id", "created_at", "updated_at"}
        if set(fields) - allowed:
            raise ValueError("Unbekannte Felder")
        now = _now()
        with self._lock, self._conn:
            if connector_id is None:
                data = {**fields, "created_at": now, "updated_at": now}
                cur = self._conn.execute(
                    f"INSERT INTO connectors ({', '.join(data)}) VALUES ({', '.join('?' for _ in data)})", tuple(data.values())
                )
                connector_id = cur.lastrowid
            else:
                data = {**fields, "updated_at": now}
                self._conn.execute(
                    f"UPDATE connectors SET {', '.join(f'{k} = ?' for k in data)} WHERE id = ?", (*data.values(), connector_id)
                )
            row = self._conn.execute("SELECT * FROM connectors WHERE id = ?", (connector_id,)).fetchone()
        return dict(row)

    def connector_delete(self, connector_id: int) -> bool:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM connector_icons WHERE connector_id = ?", (connector_id,))
            return self._conn.execute("DELETE FROM connectors WHERE id = ?", (connector_id,)).rowcount == 1

    def connector_icon_get(self, connector_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT mime, data, rev FROM connector_icons WHERE connector_id = ?", (connector_id,)).fetchone()
        return dict(row) if row else None

    def connector_icon_set(self, connector_id: int, mime: str, data: bytes) -> int:
        """Logo speichern; liefert die neue Version (sie steckt in der Bildadresse, damit der Browser nicht Altes zeigt)."""
        with self._lock, self._conn:
            row = self._conn.execute("SELECT rev FROM connector_icons WHERE connector_id = ?", (connector_id,)).fetchone()
            rev = max(int(time.time() * 1000), (row["rev"] + 1) if row else 0)  # nie zweimal dieselbe Version, auch nicht nach Entfernen und neu Setzen
            self._conn.execute(
                "INSERT INTO connector_icons (connector_id, mime, data, rev) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(connector_id) DO UPDATE SET mime = excluded.mime, data = excluded.data, rev = excluded.rev",
                (connector_id, mime, data, rev),
            )
        return rev

    def connector_icon_delete(self, connector_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM connector_icons WHERE connector_id = ?", (connector_id,))

    def account_get(self, connector_id: int, profile_id: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM connector_accounts WHERE connector_id = ? AND profile_id = ?", (connector_id, profile_id)
            ).fetchone()
        return dict(row) if row else None

    def account_save(self, connector_id: int, profile_id: str, **fields: Any) -> dict[str, Any]:
        """Konto einer Person bei einem Konnektor anlegen oder ändern (nur die übergebenen Felder)."""
        _require(profile_id)
        allowed = {"secret", "status", "message", "enabled", "tools", "tool_state", "tools_at", "connected_at"}
        if set(fields) - allowed:
            raise ValueError("Unbekannte Felder")
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO connector_accounts (connector_id, profile_id) VALUES (?, ?)", (connector_id, profile_id)
            )
            if fields:
                self._conn.execute(
                    f"UPDATE connector_accounts SET {', '.join(f'{k} = ?' for k in fields)} WHERE connector_id = ? AND profile_id = ?",
                    (*fields.values(), connector_id, profile_id),
                )
            row = self._conn.execute(
                "SELECT * FROM connector_accounts WHERE connector_id = ? AND profile_id = ?", (connector_id, profile_id)
            ).fetchone()
        return dict(row)

    def account_delete(self, connector_id: int, profile_id: str) -> None:
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM connector_accounts WHERE connector_id = ? AND profile_id = ?", (connector_id, profile_id))

    def accounts_active(self, profile_id: str) -> list[dict[str, Any]]:
        """Eingeschaltete, verbundene Konten dieser Person samt Konnektor (für den Chat)."""
        return [r for r in self.connector_list(profile_id) if r["acc_exists"] and r["acc_enabled"] and r["acc_status"] == "ok"]

    # ------------------------------------------------------------------ GitHub-Konto je Person

    def github_account_get(self, profile_id: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT * FROM github_accounts WHERE profile_id = ?", (profile_id,)).fetchone()
        return dict(row) if row else None

    def github_account_save(self, profile_id: str, token: str, login: str, via: str, refresh: str = "", expires_at: float = 0.0) -> None:
        """Persönliches GitHub-Konto anlegen oder ersetzen (``token`` und ``refresh`` sind bereits verschlüsselt; ``expires_at``: Ablauf als Unix-Zeit, 0 = läuft nicht ab)."""
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO github_accounts (profile_id, token, login, via, connected_at, refresh, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(profile_id) DO UPDATE SET token = excluded.token, login = excluded.login, via = excluded.via, connected_at = excluded.connected_at, "
                "refresh = excluded.refresh, expires_at = excluded.expires_at",
                (profile_id, token, login, via, _now(), refresh, float(expires_at or 0.0)),
            )

    def github_account_renew(self, profile_id: str, token: str, refresh: str, expires_at: float) -> None:
        """Nach dem Erneuern: nur Token, Erneuerungs-Token und Ablauf ersetzen (Name, Art und Zeit des Verbindens bleiben)."""
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute("UPDATE github_accounts SET token = ?, refresh = ?, expires_at = ? WHERE profile_id = ?", (token, refresh, float(expires_at or 0.0), profile_id))

    def github_account_delete(self, profile_id: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            return self._conn.execute("DELETE FROM github_accounts WHERE profile_id = ?", (profile_id,)).rowcount > 0

    # ------------------------------------------------------------------ Skills

    def _skill_row(self, profile_id: str, skill_id: int) -> sqlite3.Row | None:
        return self._conn.execute(
            "SELECT s.*, (SELECT COALESCE(SUM(length(content)), 0) FROM skill_files f WHERE f.skill_id = s.id) AS size, "
            "(SELECT COUNT(*) FROM skill_files f WHERE f.skill_id = s.id) AS files FROM skills s WHERE s.id = ? AND s.profile_id = ?",
            (skill_id, profile_id),
        ).fetchone()

    def skill_save(
        self, profile_id: str, name: str, description: str, files: dict[str, str], *, origin: str
    ) -> dict[str, Any]:
        """Skill anlegen; gleicher Name wird ersetzt. ``origin``: ``own``, ``imported`` oder ``recommended``."""
        _require(profile_id)
        now = _now()
        with self._lock, self._conn:
            old = self._conn.execute("SELECT id FROM skills WHERE profile_id = ? AND name = ?", (profile_id, name)).fetchone()
            if old:
                skill_id = old["id"]
                self._conn.execute("DELETE FROM skill_files WHERE skill_id = ?", (skill_id,))
                self._conn.execute(
                    "UPDATE skills SET description = ?, origin = ?, updated_at = ? WHERE id = ?", (description, origin, now, skill_id)
                )
            else:
                skill_id = self._conn.execute(
                    "INSERT INTO skills (profile_id, name, description, enabled, origin, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?, ?)",
                    (profile_id, name, description, origin, now, now),
                ).lastrowid
            self._conn.executemany(
                "INSERT INTO skill_files (skill_id, path, content) VALUES (?, ?, ?)", [(skill_id, p, t) for p, t in files.items()]
            )
            row = self._skill_row(profile_id, skill_id)
        return dict(row)

    def skill_count(self, profile_id: str) -> int:
        _require(profile_id)
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) AS n FROM skills WHERE profile_id = ?", (profile_id,)).fetchone()["n"]

    def skill_exists(self, profile_id: str, name: str) -> bool:
        _require(profile_id)
        with self._lock:
            return bool(self._conn.execute("SELECT 1 FROM skills WHERE profile_id = ? AND name = ?", (profile_id, name)).fetchone())

    def skill_list(self, profile_id: str) -> list[dict[str, Any]]:
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT s.id, s.name, s.description, s.enabled, s.origin, s.updated_at, "
                "(SELECT COALESCE(SUM(length(content)), 0) FROM skill_files f WHERE f.skill_id = s.id) AS size, "
                "(SELECT COUNT(*) FROM skill_files f WHERE f.skill_id = s.id) AS files "
                "FROM skills s WHERE s.profile_id = ? ORDER BY s.name",
                (profile_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def skill_get(self, profile_id: str, skill_id: int) -> dict[str, Any] | None:
        """Ein Skill mit allen Dateien (``files``: Pfad -> Text)."""
        _require(profile_id)
        with self._lock:
            row = self._skill_row(profile_id, skill_id)
            if not row:
                return None
            files = {r["path"]: r["content"] for r in self._conn.execute("SELECT path, content FROM skill_files WHERE skill_id = ? ORDER BY path", (skill_id,))}
        return {**dict(row), "files": files}

    def skill_set_enabled(self, profile_id: str, skill_id: int, enabled: bool) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("UPDATE skills SET enabled = ? WHERE id = ? AND profile_id = ?", (int(enabled), skill_id, profile_id))
        return cur.rowcount == 1

    def skill_delete(self, profile_id: str, skill_id: int) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM skills WHERE id = ? AND profile_id = ?", (skill_id, profile_id))
        return cur.rowcount == 1

    # ------------------------------------------------------------------ Plugins (Bündel aus Skills und Konnektoren)

    _PLUGIN_JSON = ("skills", "connectors", "added_skills", "added_connectors", "notes")

    @classmethod
    def _plugin_view(cls, row: Any) -> dict[str, Any]:
        out = dict(row)
        for key in cls._PLUGIN_JSON:
            try:
                out[key] = json.loads(out[key] or "[]")
            except ValueError:
                out[key] = []
        return out

    def plugin_list(self, profile_id: str) -> list[dict[str, Any]]:
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute("SELECT * FROM plugins WHERE profile_id = ? ORDER BY name COLLATE NOCASE", (profile_id,)).fetchall()
        return [self._plugin_view(r) for r in rows]

    def plugin_get(self, profile_id: str, plugin_id: int) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT * FROM plugins WHERE profile_id = ? AND id = ?", (profile_id, plugin_id)).fetchone()
        return self._plugin_view(row) if row else None

    def plugin_by_key(self, profile_id: str, key: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT * FROM plugins WHERE profile_id = ? AND key = ?", (profile_id, key)).fetchone()
        return self._plugin_view(row) if row else None

    def plugin_count(self, profile_id: str) -> int:
        _require(profile_id)
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) AS n FROM plugins WHERE profile_id = ?", (profile_id,)).fetchone()["n"]

    def plugin_save(self, profile_id: str, key: str, **fields: Any) -> dict[str, Any]:
        """Plugin anlegen oder (gleicher Schlüssel) aktualisieren. Listen-Felder werden als JSON gespeichert."""
        _require(profile_id)
        values = {k: (json.dumps(v, ensure_ascii=False, separators=(",", ":")) if k in self._PLUGIN_JSON else v) for k, v in fields.items()}
        with self._lock, self._conn:
            old = self._conn.execute("SELECT id FROM plugins WHERE profile_id = ? AND key = ?", (profile_id, key)).fetchone()
            if old:
                if values:
                    cols = ", ".join(f"{k} = ?" for k in values)
                    self._conn.execute(f"UPDATE plugins SET {cols} WHERE id = ?", (*values.values(), old["id"]))
                plugin_id = old["id"]
            else:
                cols = ["profile_id", "key", "created_at", *values]
                plugin_id = self._conn.execute(
                    f"INSERT INTO plugins ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                    (profile_id, key, _now(), *values.values()),
                ).lastrowid
            row = self._conn.execute("SELECT * FROM plugins WHERE id = ?", (plugin_id,)).fetchone()
        return self._plugin_view(row)

    def plugin_delete(self, profile_id: str, plugin_id: int) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM plugins WHERE id = ? AND profile_id = ?", (plugin_id, profile_id))
        return cur.rowcount == 1

    def skills_active(self, profile_id: str) -> list[dict[str, Any]]:
        """Eingeschaltete Skills der Person (gelten in allen Chats)."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, description, origin FROM skills WHERE profile_id = ? AND enabled = 1 ORDER BY name", (profile_id,)
            ).fetchall()
        return [{"id": r["id"], "name": r["name"], "description": r["description"], "origin": r["origin"], "imported": r["origin"] == "imported"} for r in rows]

    def chat_project_id(self, profile_id: str, chat_id: str) -> str | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT project_id FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)
            ).fetchone()
        return row["project_id"] if row else None

    # --------------------------------------------------------------- Gedächtnis

    @staticmethod
    def _memory_owner(scope: str, profile_id: str) -> str:
        if scope == "household":
            return ""
        if scope == "person":
            return _require(profile_id)
        raise ValueError("scope muss household oder person sein")

    def memory_list(self, scope: str, profile_id: str = "", auto: bool | None = None) -> list[dict[str, Any]]:
        """Einträge des Haushalts (``scope='household'``) oder einer Person; Person nie ohne Profil-ID.

        ``auto``: ``False`` = ohne die automatisch erfassten Überblick-Einträge, ``True`` = nur diese, ``None`` = alle.
        """
        owner = self._memory_owner(scope, profile_id)
        extra = "" if auto is None else (" AND author = ?" if auto else " AND author <> ?")
        params: tuple = (scope, owner) if auto is None else (scope, owner, AUTO_AUTHOR)
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, topic, content, author, origin, created_at, updated_at FROM memories WHERE scope = ? AND owner = ?" + extra
                + " ORDER BY topic COLLATE NOCASE",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def memory_count(self, scope: str, profile_id: str = "") -> int:
        """Anzahl der Einträge für die Obergrenze; die automatisch erfassten des Überblicks zählen nicht mit."""
        owner = self._memory_owner(scope, profile_id)
        with self._lock:
            return self._conn.execute(
                "SELECT COUNT(*) FROM memories WHERE scope = ? AND owner = ? AND author <> ?", (scope, owner, AUTO_AUTHOR)
            ).fetchone()[0]

    def memory_replace_auto(self, entries: list[tuple[str, str]]) -> int:
        """Den automatisch erfassten Überblick im Haushalt ersetzen (alles oder nichts); liefert die Anzahl neuer Einträge."""
        now = _now()
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM memories WHERE scope = 'household' AND owner = '' AND author = ?", (AUTO_AUTHOR,))
            for topic, content in entries:
                self._conn.execute(
                    "INSERT INTO memories (scope, owner, topic, content, author, created_at, updated_at) "
                    "VALUES ('household', '', ?, ?, ?, ?, ?) "
                    "ON CONFLICT(scope, owner, topic) DO UPDATE SET content = excluded.content, author = excluded.author, "
                    "updated_at = excluded.updated_at",
                    (topic, content, AUTO_AUTHOR, now, now),
                )
        return len(entries)

    def state_get(self, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT value FROM app_state WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def state_set(self, key: str, value: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO app_state (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    # ------------------------------------------------------------- Änderungen an Home Assistant

    def change_add(self, row: dict[str, Any], *, keep: int, keep_bytes: int) -> None:
        """Eintrag anlegen und die ältesten verwerfen, sobald Anzahl oder Platz überschritten sind (der neue bleibt immer)."""
        columns = ("ts", "profile_id", "actor", "chat_id", "kind", "action", "ident", "name", "before", "after", "undoable")
        with self._lock, self._conn:
            new = self._conn.execute(
                f"INSERT INTO ha_changes ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                tuple(int(row[c]) if c == "undoable" else row[c] for c in columns),
            ).lastrowid
            total, drop = 0, []
            rows = self._conn.execute("SELECT id, coalesce(length(before), 0) + coalesce(length(after), 0) AS size FROM ha_changes ORDER BY id DESC").fetchall()
            for n, old in enumerate(rows):
                total += old["size"]
                if old["id"] != new and (n >= keep or total > keep_bytes):
                    drop.append((old["id"],))
            self._conn.executemany("DELETE FROM ha_changes WHERE id = ?", drop)

    def change_list(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, ts, profile_id, actor, chat_id, kind, action, ident, name, undoable, undone_at, undone_by FROM ha_changes ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def change_get(self, change_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM ha_changes WHERE id = ?", (change_id,)).fetchone()
        return dict(row) if row else None

    def change_undone(self, change_id: int, actor: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE ha_changes SET undone_at = ?, undone_by = ? WHERE id = ?", (time.time(), actor[:100], change_id))

    def memory_save(self, scope: str, profile_id: str, topic: str, content: str, author: str = "", origin: str = "") -> dict[str, Any]:
        """Eintrag anlegen oder (gleiches Thema, Groß-/Kleinschreibung egal) aktualisieren."""
        owner = self._memory_owner(scope, profile_id)
        origin = origin if origin in MEMORY_ORIGINS else ""
        now = _now()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO memories (scope, owner, topic, content, author, origin, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(scope, owner, topic) DO UPDATE SET content = excluded.content, author = excluded.author, "
                "origin = excluded.origin, updated_at = excluded.updated_at",
                (scope, owner, topic, content, author, origin, now, now),
            )
            row = self._conn.execute(
                "SELECT id, topic, content, author, origin, created_at, updated_at FROM memories WHERE scope = ? AND owner = ? AND topic = ? COLLATE NOCASE",
                (scope, owner, topic),
            ).fetchone()
        return dict(row)

    # ------------------------------------------------------------ Chats teilen

    def share_snapshot(self, profile_id: str, chat_id: str) -> tuple[str, list[dict[str, str]]] | None:
        """Titel und Text des Chats für eine Freigabe: nur Rolle, Text und Zeit; keine Anhänge, keine Werkzeugprotokolle (Gedächtnis-Hinweise u. a.)."""
        chat = self.get_chat(profile_id, chat_id)
        found = self.list_messages(profile_id, chat_id) if chat else None
        if chat is None or found is None:
            return None
        out = []
        for m in found:
            text = m["content"] or ""
            if not text.strip() and m.get("attachments"):
                text = "_(Anhang, wird nicht mitgeteilt)_"
            if text.strip():
                out.append({"role": m["role"], "content": text, "at": m["created_at"]})
        return chat["title"], out

    def share_upsert(
        self, profile_id: str, chat_id: str, mode: str, title: str, messages: list[dict[str, str]], expires_days: int | None = None
    ) -> dict[str, Any] | None:
        """Freigabe anlegen oder aktualisieren (Stand neu). ``expires_days``: 0 = nie, ``None`` = bei bestehender Freigabe unverändert."""
        _require(profile_id)
        if mode not in ("instance", "public"):
            raise ValueError("mode muss instance oder public sein")
        now = _now()
        snapshot = json.dumps(messages, ensure_ascii=False)
        with self._lock, self._conn:
            if self._conn.execute("SELECT 1 FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)).fetchone() is None:
                return None
            old = self._conn.execute("SELECT id, expires_at FROM chat_shares WHERE chat_id = ? AND mode = ?", (chat_id, mode)).fetchone()
            if expires_days is None and old is not None:
                expires = old["expires_at"]
            elif expires_days:
                expires = (datetime.now(timezone.utc) + timedelta(days=expires_days)).isoformat(timespec="seconds")
            else:
                expires = None
            if old is None:
                self._conn.execute(
                    "INSERT INTO chat_shares (id, chat_id, profile_id, mode, token, title, snapshot, taken_at, created_at, expires_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (uuid.uuid4().hex, chat_id, profile_id, mode, secrets.token_urlsafe(32), title, snapshot, now, now, expires),
                )
            else:
                self._conn.execute(
                    "UPDATE chat_shares SET title = ?, snapshot = ?, taken_at = ?, expires_at = ? WHERE chat_id = ? AND mode = ?",
                    (title, snapshot, now, expires, chat_id, mode),
                )
        return self.share_get(profile_id, chat_id, mode)

    @staticmethod
    def _share(row: sqlite3.Row, with_messages: bool = False) -> dict[str, Any]:
        data = {k: row[k] for k in ("id", "chat_id", "profile_id", "mode", "token", "title", "taken_at", "created_at", "expires_at", "opens")}
        if with_messages:
            try:
                data["messages"] = json.loads(row["snapshot"])
            except ValueError:
                data["messages"] = []
        return data

    def share_get(self, profile_id: str, chat_id: str, mode: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM chat_shares WHERE chat_id = ? AND profile_id = ? AND mode = ?", (chat_id, profile_id, mode)
            ).fetchone()
        return self._share(row) if row else None

    def share_delete(self, profile_id: str, chat_id: str, mode: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM chat_shares WHERE chat_id = ? AND profile_id = ? AND mode = ?", (chat_id, profile_id, mode))
        return cur.rowcount == 1

    def share_read(self, share_id: str = "", token: str = "", mode: str = "instance") -> dict[str, Any] | None:
        """Freigabe samt Text lesen, über ihre Kennung (``instance``) oder das Zeichen der Adresse (``public``). Abgelaufene gibt es nicht mehr."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM chat_shares WHERE mode = ? AND " + ("id = ?" if share_id else "token = ?"), (mode, share_id or token)
            ).fetchone()
            if row is None:
                return None
            if row["expires_at"] and row["expires_at"] <= _now():
                with self._conn:
                    self._conn.execute("DELETE FROM chat_shares WHERE id = ?", (row["id"],))
                return None
        return self._share(row, with_messages=True)

    def share_open(self, profile_id: str, token: str) -> dict[str, Any] | None:
        """Link zu einer Freigabe in der Instanz öffnen: merkt sich, wer ihn geöffnet hat (erscheint unter „Geteilt“).
        Gibt die Freigabe (ohne Text) zurück, ``own`` = die eigene. Unbekannte und abgelaufene Links geben ``None``."""
        _require(profile_id)
        row = self.share_read(token=token, mode="instance")
        if row is None:
            return None
        row.pop("messages", None)
        row["own"] = row["profile_id"] == profile_id
        if not row["own"]:
            now = _now()
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO share_access (share_id, profile_id, first_at, last_at, opens) VALUES (?, ?, ?, ?, 1) "
                    "ON CONFLICT (share_id, profile_id) DO UPDATE SET last_at = excluded.last_at, opens = opens + 1",
                    (row["id"], profile_id, now, now),
                )
        return row

    def share_has_access(self, profile_id: str, share_id: str) -> bool:
        _require(profile_id)
        with self._lock:
            return self._conn.execute("SELECT 1 FROM share_access WHERE share_id = ? AND profile_id = ?", (share_id, profile_id)).fetchone() is not None

    def shares_opened_by(self, profile_id: str) -> list[dict[str, Any]]:
        """Freigaben anderer Personen, deren Link diese Person geöffnet hat (zuletzt geöffnete zuerst), ohne Text."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT s.*, a.first_at AS opened_at FROM share_access a JOIN chat_shares s ON s.id = a.share_id "
                "WHERE a.profile_id = ? AND s.mode = 'instance' AND (s.expires_at IS NULL OR s.expires_at > ?) ORDER BY a.last_at DESC",
                (profile_id, _now()),
            ).fetchall()
        out = []
        for r in rows:
            item = self._share(r)
            item["opened_at"] = r["opened_at"]
            out.append(item)
        return out

    def share_access_remove(self, profile_id: str, share_id: str) -> bool:
        """Eine Freigabe aus der eigenen Liste „Geteilt“ entfernen (der Link kann sie jederzeit wieder holen)."""
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM share_access WHERE share_id = ? AND profile_id = ?", (share_id, profile_id))
        return cur.rowcount == 1

    def share_viewers(self, share_id: str) -> list[dict[str, Any]]:
        """Wer den Link einer Freigabe in der Instanz geöffnet hat (zuletzt geöffnete zuerst)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT profile_id, first_at, last_at, opens FROM share_access WHERE share_id = ? ORDER BY last_at DESC", (share_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def share_count_open(self, share_id: str) -> None:
        """Einen Abruf des öffentlichen Links zählen."""
        with self._lock, self._conn:
            self._conn.execute("UPDATE chat_shares SET opens = opens + 1 WHERE id = ?", (share_id,))

    def share_modes(self, profile_id: str) -> dict[str, list[str]]:
        """Welche Chats der Person gerade geteilt sind: ``{chat_id: ['instance', 'public']}`` (abgelaufene Freigaben zählen nicht)."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT chat_id, mode FROM chat_shares WHERE profile_id = ? AND (expires_at IS NULL OR expires_at > ?) ORDER BY mode",
                (profile_id, _now()),
            ).fetchall()
        out: dict[str, list[str]] = {}
        for row in rows:
            out.setdefault(row["chat_id"], []).append(row["mode"])
        return out

    def share_sweep(self) -> int:
        with self._lock, self._conn:
            now = _now()
            gone = self._conn.execute("DELETE FROM chat_shares WHERE expires_at IS NOT NULL AND expires_at <= ?", (now,)).rowcount
            return gone + self._conn.execute("DELETE FROM artifact_shares WHERE expires_at IS NOT NULL AND expires_at <= ?", (now,)).rowcount

    def import_chat(self, profile_id: str, title: str, messages: list[dict[str, str]]) -> dict[str, Any]:
        """Verlauf einer geteilten Unterhaltung als eigenen Chat anlegen (``imported``: Inhalt ist fremd, Änderungen fragen immer nach)."""
        chat = self.create_chat(profile_id, title)
        assert chat is not None
        with self._lock, self._conn:
            self._conn.execute("UPDATE chats SET imported = 1 WHERE id = ? AND profile_id = ?", (chat["id"], profile_id))
        for m in messages:
            self.add_message(profile_id, chat["id"], m["role"] if m["role"] in ("user", "assistant") else "user", m["content"])
        self.set_chat_unread(profile_id, chat["id"], False)
        chat["imported"] = True
        return self.get_chat(profile_id, chat["id"]) or chat

    # ------------------------------------------------- Gedächtnis des Projekts

    def project_memory_list(self, profile_id: str, project_id: str) -> list[dict[str, Any]] | None:
        """Einträge des Projektgedächtnisses; ``None``, wenn das Projekt nicht dem Profil gehört."""
        _require(profile_id)
        with self._lock:
            if not self._owns_project_locked(profile_id, project_id):
                return None
            rows = self._conn.execute(
                "SELECT id, topic, content, author, origin, created_at, updated_at FROM project_memories WHERE project_id = ? AND profile_id = ? "
                "ORDER BY topic COLLATE NOCASE", (project_id, profile_id),
            ).fetchall()
        return [dict(r) for r in rows]

    def _owns_project_locked(self, profile_id: str, project_id: str) -> bool:
        return self._conn.execute("SELECT 1 FROM projects WHERE id = ? AND profile_id = ?", (project_id, profile_id)).fetchone() is not None

    def project_memory_save(
        self, profile_id: str, project_id: str, topic: str, content: str, author: str = "", origin: str = "", chat_id: str = ""
    ) -> dict[str, Any] | None:
        _require(profile_id)
        origin = origin if origin in MEMORY_ORIGINS else ""
        now = _now()
        with self._lock, self._conn:
            if not self._owns_project_locked(profile_id, project_id):
                return None
            self._conn.execute(
                "INSERT INTO project_memories (profile_id, project_id, topic, content, author, origin, created_at, updated_at, chat_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id, topic) DO UPDATE SET content = excluded.content, author = excluded.author, origin = excluded.origin, updated_at = excluded.updated_at, "
                "chat_id = CASE WHEN excluded.chat_id IS NULL THEN project_memories.chat_id ELSE excluded.chat_id END",
                (profile_id, project_id, topic, content, author, origin, now, now, chat_id or None),
            )
            row = self._conn.execute(
                "SELECT id, topic, content, author, origin, created_at, updated_at FROM project_memories WHERE project_id = ? AND topic = ? COLLATE NOCASE",
                (project_id, topic),
            ).fetchone()
        return dict(row)

    def project_memory_get(self, profile_id: str, project_id: str, topic: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT id, topic, content, author, origin, created_at, updated_at FROM project_memories "
                "WHERE project_id = ? AND profile_id = ? AND topic = ? COLLATE NOCASE", (project_id, profile_id, topic),
            ).fetchone()
        return dict(row) if row else None

    def project_memory_count(self, profile_id: str, project_id: str) -> int:
        _require(profile_id)
        with self._lock:
            return self._conn.execute(
                "SELECT COUNT(*) FROM project_memories WHERE project_id = ? AND profile_id = ?", (project_id, profile_id)
            ).fetchone()[0]

    def project_memory_delete(self, profile_id: str, project_id: str, memory_id: int | None = None, topic: str = "") -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            if memory_id is not None:
                cur = self._conn.execute(
                    "DELETE FROM project_memories WHERE id = ? AND project_id = ? AND profile_id = ?", (memory_id, project_id, profile_id)
                )
            else:
                cur = self._conn.execute(
                    "DELETE FROM project_memories WHERE topic = ? COLLATE NOCASE AND project_id = ? AND profile_id = ?", (topic, project_id, profile_id)
                )
        return cur.rowcount == 1

    def profile_instructions(self, profile_id: str) -> str:
        """„Meine Anweisungen“ der Person (gelten in allen ihren Chats); leer, wenn keine gesetzt sind."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT instructions FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return (row["instructions"] if row else "") or ""

    def set_profile_instructions(self, profile_id: str, text: str) -> str:
        _require(profile_id)
        text = text.strip()[:INSTRUCTIONS_MAX]
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO profiles (id) VALUES (?)", (profile_id,))
            self._conn.execute("UPDATE profiles SET instructions = ? WHERE id = ?", (text, profile_id))
        return text

    def replace_models(self, replacements: dict[str, str]) -> int:
        """Gespeicherte Modellwahlen (Person, Chat, geplante Aufgabe) auf den Nachfolger umstellen; gibt die Anzahl zurück."""
        changed = 0
        with self._lock, self._conn:
            for old, new in replacements.items():
                for statement in (
                    "UPDATE profiles SET default_model = ? WHERE default_model = ?",
                    "UPDATE chats SET model = ? WHERE model = ?",
                    "UPDATE schedules SET model = ? WHERE model = ?",
                ):
                    changed += self._conn.execute(statement, (new, old)).rowcount
        return changed

    def profile_default_model(self, profile_id: str) -> str:
        """Standardmodell dieser Person für neue Chats; leer = Auto (das in der App eingestellte Modell)."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT default_model FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return (row["default_model"] if row else "") or ""

    def set_profile_default_model(self, profile_id: str, model: str) -> str:
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO profiles (id) VALUES (?)", (profile_id,))
            self._conn.execute("UPDATE profiles SET default_model = ? WHERE id = ?", (model, profile_id))
        return model

    def profile_voice_gender(self, profile_id: str) -> str:
        """Gewählte Stimme beim Sprechen; leer = Standard (weiblich)."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT voice_gender FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return (row["voice_gender"] if row else "") or ""

    def set_profile_voice_gender(self, profile_id: str, gender: str) -> str:
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO profiles (id) VALUES (?)", (profile_id,))
            self._conn.execute("UPDATE profiles SET voice_gender = ? WHERE id = ?", (gender, profile_id))
        return gender

    def profile_design(self, profile_id: str) -> str:
        """Hintergrund-Muster dieser Person; leer = Standard (Punktraster)."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT design FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return (row["design"] if row else "") or ""

    def set_profile_design(self, profile_id: str, design: str) -> str:
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO profiles (id) VALUES (?)", (profile_id,))
            self._conn.execute("UPDATE profiles SET design = ? WHERE id = ?", (design, profile_id))
        return design

    def profile_ha_look(self, profile_id: str) -> dict[str, Any] | None:
        """Zuletzt gesehenes Home-Assistant-Theme dieser Person ({mode, vars}) oder None."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT ha_look FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        try:
            look = json.loads(row["ha_look"]) if row and row["ha_look"] else None
        except ValueError:
            return None
        return look if isinstance(look, dict) else None

    def set_profile_ha_look(self, profile_id: str, look: dict[str, Any]) -> None:
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO profiles (id) VALUES (?)", (profile_id,))
            self._conn.execute("UPDATE profiles SET ha_look = ? WHERE id = ?", (json.dumps(look, ensure_ascii=False, sort_keys=True), profile_id))

    # ------------------------------------------------- Schreibstile

    def style_list(self, profile_id: str) -> list[dict[str, Any]]:
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, description, instructions, created_at FROM styles WHERE profile_id = ? ORDER BY name COLLATE NOCASE", (profile_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def style_get(self, profile_id: str, style_id: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT id, name, description, instructions, created_at FROM styles WHERE profile_id = ? AND id = ?", (profile_id, style_id)
            ).fetchone()
        return dict(row) if row else None

    def style_count(self, profile_id: str) -> int:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) AS n FROM styles WHERE profile_id = ?", (profile_id,)).fetchone()["n"]

    def style_save(self, profile_id: str, style_id: str | None, name: str, description: str, instructions: str) -> dict[str, Any] | None:
        """Neuen Stil anlegen (``style_id`` None) oder einen eigenen ändern; None, wenn er nicht zur Person gehört."""
        _require(profile_id)
        with self._lock, self._conn:
            if style_id is None:
                style_id = uuid.uuid4().hex[:16]
                self._conn.execute(
                    "INSERT INTO styles (id, profile_id, name, description, instructions, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (style_id, profile_id, name, description, instructions, _now()),
                )
            else:
                cur = self._conn.execute(
                    "UPDATE styles SET name = ?, description = ?, instructions = ? WHERE id = ? AND profile_id = ?",
                    (name, description, instructions, style_id, profile_id),
                )
                if cur.rowcount != 1:
                    return None
        return self.style_get(profile_id, style_id)

    def style_delete(self, profile_id: str, style_id: str) -> bool:
        """Eigenen Stil löschen; Chats und Standard, die ihn nutzten, fallen auf „Standard“ zurück."""
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM styles WHERE id = ? AND profile_id = ?", (style_id, profile_id))
            if cur.rowcount == 1:
                self._conn.execute("UPDATE chats SET style_id = '' WHERE profile_id = ? AND style_id = ?", (profile_id, style_id))
                self._conn.execute("UPDATE profiles SET default_style = '' WHERE id = ? AND default_style = ?", (profile_id, style_id))
        return cur.rowcount == 1

    def profile_default_style(self, profile_id: str) -> str:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT default_style FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return (row["default_style"] if row else "") or ""

    def set_profile_default_style(self, profile_id: str, style_id: str) -> str:
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO profiles (id) VALUES (?)", (profile_id,))
            self._conn.execute("UPDATE profiles SET default_style = ? WHERE id = ?", (style_id, profile_id))
        return style_id

    def set_chat_style(self, profile_id: str, chat_id: str, style_id: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("UPDATE chats SET style_id = ? WHERE id = ? AND profile_id = ?", (style_id, chat_id, profile_id))
        return cur.rowcount == 1

    def memory_get(self, scope: str, profile_id: str, topic: str) -> dict[str, Any] | None:
        """Ein Eintrag mit Thema (Groß-/Kleinschreibung egal); der automatisch erfasste Überblick zählt nicht."""
        owner = self._memory_owner(scope, profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT id, topic, content, author, origin, created_at, updated_at FROM memories "
                "WHERE scope = ? AND owner = ? AND topic = ? COLLATE NOCASE AND author <> ?", (scope, owner, topic, AUTO_AUTHOR),
            ).fetchone()
        return dict(row) if row else None

    def memory_has_topic(self, scope: str, profile_id: str, topic: str) -> bool:
        owner = self._memory_owner(scope, profile_id)
        with self._lock:
            return self._conn.execute(
                "SELECT 1 FROM memories WHERE scope = ? AND owner = ? AND topic = ? COLLATE NOCASE AND author <> ?", (scope, owner, topic, AUTO_AUTHOR)
            ).fetchone() is not None

    def memory_delete(self, scope: str, profile_id: str, memory_id: int) -> bool:
        owner = self._memory_owner(scope, profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM memories WHERE id = ? AND scope = ? AND owner = ? AND author <> ?", (memory_id, scope, owner, AUTO_AUTHOR)
            )
        return cur.rowcount == 1

    def memory_delete_topic(self, scope: str, profile_id: str, topic: str) -> bool:
        owner = self._memory_owner(scope, profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM memories WHERE scope = ? AND owner = ? AND topic = ? COLLATE NOCASE AND author <> ?", (scope, owner, topic, AUTO_AUTHOR)
            )
        return cur.rowcount == 1

    # ------------------------------------------------------- erzeugte Dateien

    def _outfile_path(self, file_id: str) -> Path:
        """Pfad der Datei; nur 32 Hexzeichen sind erlaubt, und das Ergebnis muss im Dateiordner liegen."""
        if not _FILE_ID.fullmatch(file_id or ""):
            raise ValueError("ungültige Dateikennung")
        root = os.path.normpath(str(self.files_dir))
        full = os.path.normpath(os.path.join(root, file_id))
        if not full.startswith(root + os.sep):
            raise ValueError("ungültige Dateikennung")
        return Path(full)

    def outfile_add(
        self, profile_id: str, chat_id: str, name: str, mime: str, data: bytes, keep_days: int, origin: str = "ai"
    ) -> dict[str, Any] | None:
        """Eine Datei dieses Chats ablegen (Inhalt auf der Platte, Angaben in der Datenbank). ``None``: Chat unbekannt.

        ``origin``: ``ai`` (von der KI erzeugt oder bearbeitet) oder ``attached`` (von der Person angehängt).
        """
        _require(profile_id)
        origin = "attached" if origin == "attached" else "ai"
        if str(mime).startswith("image/"):
            keep_days = max(keep_days, self.image_keep_days)  # Bilder bleiben länger als andere Dateien (Option images.keep_days)
        file_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        with self._lock:
            owned = self._conn.execute("SELECT 1 FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)).fetchone()
            if not owned:
                return None
            self.files_dir.mkdir(parents=True, exist_ok=True)
            target = self._outfile_path(file_id)
            partial = target.with_name(file_id + ".part")
            partial.write_bytes(data)
            os.replace(partial, target)
            try:
                with self._conn:
                    self._conn.execute(
                        "INSERT INTO outfiles (id, profile_id, chat_id, name, mime, size, created_at, expires_at, origin) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (file_id, profile_id, chat_id, name, mime, len(data), now.isoformat(timespec="seconds"),
                         (now + timedelta(days=max(1, keep_days))).isoformat(timespec="seconds"), origin),
                    )
            except sqlite3.Error:
                target.unlink(missing_ok=True)
                raise
        return {"id": file_id, "name": name, "mime": mime, "size": len(data)}

    def outfile_extend_images(self, days: int) -> int:
        """Vorhandene Bilder auf mindestens ``days`` Tage ab ihrer Erzeugung verlängern (nie verkürzen); liefert die Anzahl."""
        days = max(1, int(days))
        changed = 0
        with self._lock:
            with self._conn:
                rows = self._conn.execute(
                    "SELECT id, created_at, expires_at FROM outfiles WHERE mime LIKE 'image/%' AND expires_at > ?", (_now(),)
                ).fetchall()
                for r in rows:
                    try:
                        want = (datetime.fromisoformat(r["created_at"]) + timedelta(days=days)).isoformat(timespec="seconds")
                    except ValueError:
                        continue
                    if want > r["expires_at"]:
                        self._conn.execute("UPDATE outfiles SET expires_at = ? WHERE id = ?", (want, r["id"]))
                        changed += 1
        return changed

    def outfile_open(self, profile_id: str, file_id: str) -> tuple[dict[str, Any], Path] | None:
        """Datei zum Herunterladen: nur für den Besitzer und solange sie nicht abgelaufen ist."""
        _require(profile_id)
        if not _FILE_ID.fullmatch(file_id or ""):
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT id, name, mime, size FROM outfiles WHERE id = ? AND profile_id = ? AND expires_at > ?", (file_id, profile_id, _now())
            ).fetchone()
        path = self._outfile_path(file_id)
        if not row or not path.is_file():
            return None
        return dict(row), path

    def outfile_info(self, profile_id: str, file_id: str) -> dict[str, Any] | None:
        """Angaben zu einer Datei (nur eigene, nicht abgelaufen), samt der Kennung ihrer neuesten Fassung im selben Chat."""
        _require(profile_id)
        if not _FILE_ID.fullmatch(file_id or ""):
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT id, chat_id, name, mime, size, origin, created_at, expires_at FROM outfiles WHERE id = ? AND profile_id = ? AND expires_at > ?",
                (file_id, profile_id, _now()),
            ).fetchone()
            if not row:
                return None
            latest = self._conn.execute(
                "SELECT id FROM outfiles WHERE profile_id = ? AND chat_id = ? AND name = ? AND expires_at > ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                (profile_id, row["chat_id"], row["name"], _now()),
            ).fetchone()
        info = dict(row)
        info["latest_id"] = latest["id"] if latest else row["id"]
        return info

    def outfile_versions(self, profile_id: str, file_id: str) -> list[dict[str, Any]] | None:
        """Alle noch abrufbaren Fassungen der Datei (gleicher Chat, gleicher Name), älteste zuerst. ``None``: Datei unbekannt oder abgelaufen."""
        _require(profile_id)
        if not _FILE_ID.fullmatch(file_id or ""):
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT chat_id, name FROM outfiles WHERE id = ? AND profile_id = ? AND expires_at > ?", (file_id, profile_id, _now())
            ).fetchone()
            if not row:
                return None
            rows = self._conn.execute(
                "SELECT id, size, origin, created_at FROM outfiles WHERE profile_id = ? AND chat_id = ? AND name = ? AND expires_at > ? "
                "ORDER BY created_at ASC, rowid ASC",
                (profile_id, row["chat_id"], row["name"], _now()),
            ).fetchall()
        return [dict(r) for r in rows if self._outfile_path(r["id"]).is_file()]

    def outfile_bytes(self, profile_id: str, chat_id: str, name: str) -> bytes | None:
        """Inhalt der zuletzt in diesem Chat erzeugten Datei mit diesem Namen (für Commits zu GitHub)."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM outfiles WHERE profile_id = ? AND chat_id = ? AND name = ? AND expires_at > ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                (profile_id, chat_id, name, _now()),
            ).fetchone()
        if not row:
            return None
        try:
            return self._outfile_path(row["id"]).read_bytes()
        except OSError:
            return None

    def outfile_list(self, profile_id: str, chat_id: str) -> list[dict[str, Any]]:
        """Die Dateien dieses Chats (je Name die neueste Fassung), neueste zuerst."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, mime, size, origin, created_at FROM outfiles WHERE profile_id = ? AND chat_id = ? AND expires_at > ? "
                "ORDER BY created_at DESC, rowid DESC",
                (profile_id, chat_id, _now()),
            ).fetchall()
        seen: set[str] = set()
        result = []
        for row in rows:
            if row["name"] in seen:
                continue
            seen.add(row["name"])
            result.append(dict(row))
        return result

    def outfile_usage(self, profile_id: str) -> int:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT COALESCE(SUM(size), 0) AS n FROM outfiles WHERE profile_id = ? AND expires_at > ?", (profile_id, _now())).fetchone()
        return int(row["n"])

    def image_usage(self, profile_id: str, month: str) -> int:
        """Wie viele Bilder von OpenAI oder Google diese Person in diesem Monat (``JJJJ-MM``) erzeugt hat."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT count FROM image_usage WHERE profile_id = ? AND month = ?", (profile_id, month)).fetchone()
        return int(row["count"]) if row else 0

    def image_usage_total(self, month: str) -> int:
        """Bilder von OpenAI oder Google, die alle Personen zusammen in diesem Monat (``JJJJ-MM``) erzeugt haben."""
        with self._lock:
            row = self._conn.execute("SELECT COALESCE(SUM(count), 0) AS n FROM image_usage WHERE month = ?", (month,)).fetchone()
        return int(row["n"])

    def image_usage_add(self, profile_id: str, month: str) -> int:
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO image_usage (profile_id, month, count) VALUES (?, ?, 1) ON CONFLICT(profile_id, month) DO UPDATE SET count = count + 1",
                (profile_id, month),
            )
            row = self._conn.execute("SELECT count FROM image_usage WHERE profile_id = ? AND month = ?", (profile_id, month)).fetchone()
        return int(row["count"])

    def research_used(self, profile_id: str, day: str) -> int:
        """Deep-Research-Läufe, die diese Person an diesem Tag (``JJJJ-MM-TT``) schon gestartet hat."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT runs FROM research_runs WHERE profile_id = ? AND day = ?", (profile_id, day)).fetchone()
        return int(row["runs"]) if row else 0

    def research_reserve(self, profile_id: str, day: str, limit: int) -> bool:
        """Einen Lauf vormerken, solange das Tageslimit nicht erreicht ist (atomar). ``False``: Limit erreicht."""
        _require(profile_id)
        with self._lock, self._conn:
            row = self._conn.execute("SELECT runs FROM research_runs WHERE profile_id = ? AND day = ?", (profile_id, day)).fetchone()
            used = int(row["runs"]) if row else 0
            if used >= limit:
                return False
            self._conn.execute(
                "INSERT INTO research_runs (profile_id, day, runs) VALUES (?, ?, 1) "
                "ON CONFLICT(profile_id, day) DO UPDATE SET runs = runs + 1", (profile_id, day),
            )
            self._conn.execute("DELETE FROM research_runs WHERE day < date(?, '-30 day')", (day,))
        return True

    def research_release(self, profile_id: str, day: str) -> None:
        """Vorgemerkten Lauf zurückgeben (er hat nichts verbraucht, z. B. Fehler vor der ersten Suche)."""
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute("UPDATE research_runs SET runs = MAX(0, runs - 1) WHERE profile_id = ? AND day = ?", (profile_id, day))

    def token_usage(self, profile_id: str, month: str, provider: str = "openai") -> int:
        """Wie viele Token (Eingabe plus Ausgabe) diese Person in diesem Monat (``JJJJ-MM``) bei diesem Anbieter verbraucht hat."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT tokens FROM token_usage WHERE profile_id = ? AND month = ? AND provider = ?", (profile_id, month, provider)
            ).fetchone()
        return int(row["tokens"]) if row else 0

    def token_usage_total(self, month: str, provider: str = "openai") -> int:
        """Token (Eingabe plus Ausgabe) aller Personen zusammen in diesem Monat (``JJJJ-MM``) bei diesem Anbieter."""
        with self._lock:
            row = self._conn.execute("SELECT COALESCE(SUM(tokens), 0) AS n FROM token_usage WHERE month = ? AND provider = ?", (month, provider)).fetchone()
        return int(row["n"])

    def token_usage_add(self, profile_id: str, month: str, tokens: int, provider: str = "openai") -> int:
        _require(profile_id)
        tokens = max(0, int(tokens))
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO token_usage (profile_id, month, provider, tokens) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(profile_id, month, provider) DO UPDATE SET tokens = tokens + excluded.tokens",
                (profile_id, month, provider, tokens),
            )
            row = self._conn.execute(
                "SELECT tokens FROM token_usage WHERE profile_id = ? AND month = ? AND provider = ?", (profile_id, month, provider)
            ).fetchone()
        return int(row["tokens"])

    def usage_add(
        self, profile_id: str, provider: str, model: str = "", kind: str = "chat",
        tokens_in: int = 0, tokens_out: int = 0, cost_usd: float = 0.0, images: int = 0, ts: int | None = None,
    ) -> None:
        """Einen Verbrauch ins Protokoll schreiben (ein Aufruf der KI oder ein Bild). Es werden nur Zahlen gespeichert."""
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO usage_events (ts, profile_id, provider, model, kind, tokens_in, tokens_out, cost_usd, images) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(ts if ts is not None else time.time()), profile_id, provider[:20], model[:60], kind[:20],
                 max(0, int(tokens_in)), max(0, int(tokens_out)), max(0.0, float(cost_usd)), max(0, int(images))),
            )

    def usage_summary(self, start_ts: int, end_ts: int, start_day: str, end_day: str) -> list[dict]:
        """Verbrauch je Person im Zeitraum: frische Einträge nach Zeit, verdichtete Tage nach Datum (``JJJJ-MM-TT``, beide Grenzen eingeschlossen)."""
        rows: dict[str, dict] = {}

        def add(pid: str, calls: int, tin: int, tout: int, cost: float, images: int, claude: float) -> None:
            row = rows.setdefault(pid, {"profile_id": pid, "calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "claude_cost_usd": 0.0, "images": 0})
            row["calls"] += calls
            row["tokens_in"] += tin
            row["tokens_out"] += tout
            row["cost_usd"] += cost
            row["claude_cost_usd"] += claude  # davon Claude-Aufrufe (ohne Bilder): bei einem Abo nur ein Rechenwert, kein Geld
            row["images"] += images

        with self._lock:
            for r in self._conn.execute(
                "SELECT profile_id, COUNT(*) AS n, SUM(tokens_in) AS ti, SUM(tokens_out) AS to_, SUM(cost_usd) AS c, SUM(images) AS im, "
                "SUM(CASE WHEN provider = 'claude' AND kind <> 'image' THEN cost_usd ELSE 0 END) AS cl "
                "FROM usage_events WHERE ts >= ? AND ts < ? GROUP BY profile_id", (start_ts, end_ts),
            ):
                add(r["profile_id"], r["n"], r["ti"] or 0, r["to_"] or 0, r["c"] or 0.0, r["im"] or 0, r["cl"] or 0.0)
            for r in self._conn.execute(
                "SELECT profile_id, SUM(calls) AS n, SUM(tokens_in) AS ti, SUM(tokens_out) AS to_, SUM(cost_usd) AS c, SUM(images) AS im, "
                "SUM(CASE WHEN provider = 'claude' AND kind <> 'image' THEN cost_usd ELSE 0 END) AS cl "
                "FROM usage_daily WHERE day >= ? AND day <= ? GROUP BY profile_id", (start_day, end_day),
            ):
                add(r["profile_id"], r["n"] or 0, r["ti"] or 0, r["to_"] or 0, r["c"] or 0.0, r["im"] or 0, r["cl"] or 0.0)
        return list(rows.values())

    def last_activity(self) -> dict[str, int]:
        """Wann jede Person zuletzt etwas getan hat (Unix-Zeit): jüngster Aufruf der KI oder jüngste Änderung eines Chats. Nur Zeitpunkte, keine Inhalte."""
        found: dict[str, int] = {}
        with self._lock:
            for r in self._conn.execute("SELECT profile_id, MAX(ts) AS t FROM usage_events GROUP BY profile_id"):
                found[r["profile_id"]] = int(r["t"] or 0)
            chats = self._conn.execute("SELECT profile_id, MAX(updated_at) AS t FROM chats GROUP BY profile_id").fetchall()
        for r in chats:
            try:
                moment = datetime.fromisoformat(r["t"]).timestamp()
            except (TypeError, ValueError):
                continue
            found[r["profile_id"]] = max(found.get(r["profile_id"], 0), int(moment))
        return found

    def usage_cost_total(self, kind: str, start_ts: int, end_ts: int, start_day: str, end_day: str) -> float:
        """Summe der (geschätzten) Kosten in US-Dollar für eine Art von Aufrufen (z. B. ``image``) im Zeitraum, aller Personen zusammen."""
        with self._lock:
            fresh = self._conn.execute("SELECT SUM(cost_usd) AS c FROM usage_events WHERE kind = ? AND ts >= ? AND ts < ?", (kind, start_ts, end_ts)).fetchone()
            daily = self._conn.execute("SELECT SUM(cost_usd) AS c FROM usage_daily WHERE kind = ? AND day >= ? AND day <= ?", (kind, start_day, end_day)).fetchone()
        return float(fresh["c"] or 0.0) + float(daily["c"] or 0.0)

    def usage_compact(self, before_ts: int) -> int:
        """Einträge vor ``before_ts`` zu Tagessummen (lokales Datum) verdichten und löschen; liefert die Zahl verdichteter Einträge."""
        with self._lock, self._conn:
            old = self._conn.execute(
                "SELECT ts, profile_id, provider, kind, tokens_in, tokens_out, cost_usd, images FROM usage_events WHERE ts < ?", (int(before_ts),)
            ).fetchall()
            for r in old:
                day = datetime.fromtimestamp(r["ts"]).strftime("%Y-%m-%d")
                self._conn.execute(
                    "INSERT INTO usage_daily (day, profile_id, provider, kind, calls, tokens_in, tokens_out, cost_usd, images) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?) "
                    "ON CONFLICT(day, profile_id, provider, kind) DO UPDATE SET calls = calls + 1, tokens_in = tokens_in + excluded.tokens_in, "
                    "tokens_out = tokens_out + excluded.tokens_out, cost_usd = cost_usd + excluded.cost_usd, images = images + excluded.images",
                    (day, r["profile_id"], r["provider"], r["kind"], r["tokens_in"], r["tokens_out"], r["cost_usd"], r["images"]),
                )
            if old:
                self._conn.execute("DELETE FROM usage_events WHERE ts < ?", (int(before_ts),))
        return len(old)

    def outfile_sweep(self, grace_seconds: int = 900) -> int:
        """Abgelaufene Dateien entfernen sowie Dateien ohne Eintrag (Chat gelöscht); liefert die Anzahl entfernter Dateien."""
        removed = 0
        with self._lock:
            with self._conn:
                expired = [r["id"] for r in self._conn.execute("SELECT id FROM outfiles WHERE expires_at <= ?", (_now(),))]
                for file_id in expired:
                    self._conn.execute("DELETE FROM outfiles WHERE id = ?", (file_id,))
            known = {r["id"] for r in self._conn.execute("SELECT id FROM outfiles")}
        for file_id in expired:
            self._outfile_path(file_id).unlink(missing_ok=True)
            removed += 1
        if self.files_dir.is_dir():
            cutoff = datetime.now().timestamp() - grace_seconds  # frisch geschriebene Dateien (Eintrag folgt gleich) nicht anfassen
            for path in self.files_dir.iterdir():
                stem = path.name.removesuffix(".part")
                if path.is_file() and stem not in known and path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
                    removed += 1
        return removed

    # -------------------------------------------------------------- Nachrichten

    def add_message(
        self,
        profile_id: str,
        chat_id: str,
        role: str,
        content: str,
        attachments: list[dict] | None = None,
        tools: list[dict] | None = None,
    ) -> dict[str, Any] | None:
        """Eine Nachricht speichern. Die Frage wird sofort beim Senden abgelegt, die Antwort, sobald sie vorliegt.

        ``attachments`` = nur Angaben zu den Dateien (Name, Art, Größe), nie deren Inhalt.
        """
        _require(profile_id)
        now = _now()
        files = json.dumps(attachments, ensure_ascii=False) if attachments else None
        actions = json.dumps(tools, ensure_ascii=False) if tools else None
        with self._lock, self._conn:
            owned = self._conn.execute(
                "SELECT 1 FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)
            ).fetchone()
            if not owned:
                return None
            cur = self._conn.execute(
                "INSERT INTO messages (chat_id, profile_id, role, content, created_at, attachments, tools) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (chat_id, profile_id, role, content, now, files, actions),
            )
            self._conn.execute(
                "UPDATE chats SET updated_at = ?, archived_at = NULL, unread = CASE WHEN ? = 'assistant' THEN 1 ELSE unread END "
                "WHERE id = ? AND profile_id = ?",
                (now, role, chat_id, profile_id),
            )
        return {"id": cur.lastrowid, "role": role, "content": content, "created_at": now}

    def message_link_files(self, profile_id: str, chat_id: str, message_id: int, ids: dict[int, str]) -> bool:
        """Abgelegte Kopien (Kennungen aus ``outfiles``) bei den Anhängen einer Nutzernachricht vermerken, je Position des Anhangs.

        So zeigt der Chat angehängte Bilder auch nach dem Neuladen, solange die Kopie aufbewahrt wird (Option ``images.keep_days``)."""
        _require(profile_id)
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT attachments FROM messages WHERE id = ? AND chat_id = ? AND profile_id = ? AND role = 'user'", (message_id, chat_id, profile_id)
            ).fetchone()
            if not row or not row["attachments"]:
                return False
            try:
                items = json.loads(row["attachments"])
            except ValueError:
                return False
            changed = False
            for index, file_id in ids.items():
                if 0 <= index < len(items) and isinstance(items[index], dict) and _FILE_ID.fullmatch(str(file_id)):
                    items[index]["file_id"] = str(file_id)
                    changed = True
            if changed:
                self._conn.execute("UPDATE messages SET attachments = ? WHERE id = ?", (json.dumps(items, ensure_ascii=False), message_id))
        return changed

    # --- Artefakte: eigenständige Ergebnisse (Seite, Grafik, Dokument, Code) mit Versionen ---------------------------------

    ARTIFACT_VERSIONS_MAX = 50

    def artifact_create(self, profile_id: str, chat_id: str, kind: str, language: str, title: str, content: str, note: str = "", by: str = "ai") -> dict[str, Any] | None:
        """Neues Artefakt (Version 1) im Chat anlegen; ``None``, wenn der Chat nicht dieser Person gehört."""
        _require(profile_id)
        now = _now()
        with self._lock, self._conn:
            if not self._conn.execute("SELECT 1 FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)).fetchone():
                return None
            art_id = secrets.token_hex(6)
            self._conn.execute(
                "INSERT INTO artifacts (id, profile_id, chat_id, kind, language, title, current, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
                (art_id, profile_id, chat_id, kind, language, title, now, now),
            )
            self._conn.execute(
                "INSERT INTO artifact_versions (artifact_id, n, content, note, by, created_at) VALUES (?, 1, ?, ?, ?, ?)", (art_id, content, note[:200], by, now)
            )
        return {"id": art_id, "chat_id": chat_id, "kind": kind, "language": language, "title": title, "version": 1, "created_at": now, "updated_at": now}

    def _artifact_row(self, profile_id: str, art_id: str) -> sqlite3.Row | None:
        return self._conn.execute(
            "SELECT a.*, (SELECT MAX(n) FROM artifact_versions v WHERE v.artifact_id = a.id) AS latest, c.title AS chat_title, c.project_id AS project_id "
            "FROM artifacts a JOIN chats c ON c.id = a.chat_id AND c.profile_id = a.profile_id WHERE a.id = ? AND a.profile_id = ?", (art_id, profile_id)
        ).fetchone()

    def artifact_get(self, profile_id: str, art_id: str, version: int | None = None) -> dict[str, Any] | None:
        """Ein Artefakt mit Inhalt (neueste oder gewünschte Version) und der Liste seiner Versionen."""
        _require(profile_id)
        with self._lock:
            row = self._artifact_row(profile_id, art_id)
            if row is None:
                return None
            versions = [dict(r) for r in self._conn.execute(
                "SELECT n, note, by, created_at, LENGTH(content) AS size FROM artifact_versions WHERE artifact_id = ? ORDER BY n", (art_id,)
            )]
            n = version if version is not None else row["latest"]
            found = self._conn.execute("SELECT content FROM artifact_versions WHERE artifact_id = ? AND n = ?", (art_id, n)).fetchone()
        if found is None:
            return None
        return {
            "id": row["id"], "chat_id": row["chat_id"], "chat_title": row["chat_title"], "project_id": row["project_id"], "kind": row["kind"],
            "language": row["language"], "title": row["title"], "version": n, "latest": row["latest"], "versions": versions, "content": found["content"],
            "created_at": row["created_at"], "updated_at": row["updated_at"],
        }

    def artifact_list(
        self, profile_id: str, chat_id: str | None = None, *, query: str = "", kind: str = "", project: str | None = None, limit: int = 500,
    ) -> list[dict[str, Any]]:
        """Artefakte der Person (eines Chats oder alle), zuletzt geändert zuerst, ohne Inhalt.

        ``query``: Wörter im Titel, im Chat-Titel oder im Inhalt der neuesten Version (alle müssen vorkommen); ``in_content`` meldet, dass nur der Inhalt trifft.
        ``kind``: html, svg, markdown oder code. ``project``: Projektkennung oder ``none`` für Chats ohne Projekt.
        """
        _require(profile_id)
        where, args = ["a.profile_id = ?"], [profile_id]
        if chat_id:
            where.append("a.chat_id = ?")
            args.append(chat_id)
        if kind:
            where.append("a.kind = ?")
            args.append(kind)
        if project == "none":
            where.append("c.project_id IS NULL")
        elif project:
            where.append("c.project_id = ?")
            args.append(project)
        words = [w for w in fold(query).split() if w][:6]
        latest = "(SELECT content FROM artifact_versions v3 WHERE v3.artifact_id = a.id ORDER BY v3.n DESC LIMIT 1)"
        for word in words:
            where.append(f"(instr(fold(a.title), ?) > 0 OR instr(fold(c.title), ?) > 0 OR instr(fold({latest}), ?) > 0)")
            args += [word, word, word]
        with self._lock:
            rows = self._conn.execute(
                "SELECT a.id, a.chat_id, a.kind, a.language, a.title, a.created_at, a.updated_at, c.title AS chat_title, c.project_id AS project_id, "
                "(SELECT MAX(n) FROM artifact_versions v WHERE v.artifact_id = a.id) AS version, "
                "(SELECT v2.by FROM artifact_versions v2 WHERE v2.artifact_id = a.id ORDER BY v2.n DESC LIMIT 1) AS last_by "
                f"FROM artifacts a JOIN chats c ON c.id = a.chat_id AND c.profile_id = a.profile_id WHERE {' AND '.join(where)} "
                "ORDER BY a.updated_at DESC, a.created_at DESC LIMIT ?",
                (*args, max(1, min(limit, 1000))),
            ).fetchall()
        out = [dict(r) for r in rows]
        if words:
            for item in out:
                text = fold(f"{item['title']} {item['chat_title']}")
                item["in_content"] = not all(w in text for w in words)
        return out

    def artifact_update(self, profile_id: str, art_id: str, content: str, note: str = "", by: str = "ai", title: str | None = None) -> dict[str, Any] | None:
        """Neue Version ablegen (gleicher Inhalt: keine neue Version). Liefert ``{id, version, changed}``; ``None``, wenn es das Artefakt nicht gibt."""
        _require(profile_id)
        now = _now()
        with self._lock, self._conn:
            row = self._artifact_row(profile_id, art_id)
            if row is None:
                return None
            latest = self._conn.execute("SELECT content FROM artifact_versions WHERE artifact_id = ? AND n = ?", (art_id, row["latest"])).fetchone()
            changed = latest is None or latest["content"] != content
            version = row["latest"]
            if changed:
                version += 1
                self._conn.execute(
                    "INSERT INTO artifact_versions (artifact_id, n, content, note, by, created_at) VALUES (?, ?, ?, ?, ?, ?)", (art_id, version, content, note[:200], by, now)
                )
                self._conn.execute(
                    "DELETE FROM artifact_versions WHERE artifact_id = ? AND n <= ?", (art_id, version - self.ARTIFACT_VERSIONS_MAX)
                )
            if changed or (title and title != row["title"]):
                self._conn.execute("UPDATE artifacts SET updated_at = ?, title = ? WHERE id = ?", (now, title or row["title"], art_id))
        return {"id": art_id, "version": version, "changed": changed}

    def artifact_delete(self, profile_id: str, art_id: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM artifacts WHERE id = ? AND profile_id = ?", (art_id, profile_id))
        return cur.rowcount == 1

    # --- Artefakte teilen: nur lesen, nur der Text (Code) – nie als Seite ausgeführt ------------------------------------------
    # Wie bei Chats ein Stand vom Zeitpunkt des Teilens; eigene Tabellen, damit Chat-Freigaben unberührt bleiben.

    _ASHARE_FIELDS = ("id", "artifact_id", "profile_id", "mode", "token", "title", "kind", "language", "version", "taken_at", "created_at", "expires_at", "opens")

    def _ashare(self, row: sqlite3.Row, with_content: bool = False) -> dict[str, Any]:
        data = {k: row[k] for k in self._ASHARE_FIELDS}
        if with_content:
            data["content"] = row["content"]
        return data

    def artifact_share_upsert(self, profile_id: str, art_id: str, mode: str, expires_days: int | None = None) -> dict[str, Any] | None:
        """Aktuelle Version des Artefakts teilen oder den Stand einer Freigabe erneuern. ``expires_days``: 0 = nie, ``None`` = unverändert."""
        _require(profile_id)
        if mode not in ("instance", "public"):
            raise ValueError("mode muss instance oder public sein")
        now = _now()
        with self._lock, self._conn:
            row = self._artifact_row(profile_id, art_id)
            if row is None:
                return None
            content = self._conn.execute("SELECT content FROM artifact_versions WHERE artifact_id = ? AND n = ?", (art_id, row["latest"])).fetchone()
            if content is None:
                return None
            old = self._conn.execute("SELECT id, expires_at FROM artifact_shares WHERE artifact_id = ? AND mode = ?", (art_id, mode)).fetchone()
            if expires_days is None and old is not None:
                expires = old["expires_at"]
            elif expires_days:
                expires = (datetime.now(timezone.utc) + timedelta(days=expires_days)).isoformat(timespec="seconds")
            else:
                expires = None
            if old is None:
                self._conn.execute(
                    "INSERT INTO artifact_shares (id, artifact_id, profile_id, mode, token, title, kind, language, content, version, taken_at, created_at, expires_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (uuid.uuid4().hex, art_id, profile_id, mode, secrets.token_urlsafe(32), row["title"], row["kind"], row["language"], content["content"], row["latest"], now, now, expires),
                )
            else:
                self._conn.execute(
                    "UPDATE artifact_shares SET title = ?, kind = ?, language = ?, content = ?, version = ?, taken_at = ?, expires_at = ? WHERE artifact_id = ? AND mode = ?",
                    (row["title"], row["kind"], row["language"], content["content"], row["latest"], now, expires, art_id, mode),
                )
        return self.artifact_share_get(profile_id, art_id, mode)

    def artifact_share_get(self, profile_id: str, art_id: str, mode: str) -> dict[str, Any] | None:
        _require(profile_id)
        with self._lock:
            row = self._conn.execute("SELECT * FROM artifact_shares WHERE artifact_id = ? AND profile_id = ? AND mode = ?", (art_id, profile_id, mode)).fetchone()
        return self._ashare(row) if row else None

    def artifact_share_delete(self, profile_id: str, art_id: str, mode: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM artifact_shares WHERE artifact_id = ? AND profile_id = ? AND mode = ?", (art_id, profile_id, mode))
        return cur.rowcount == 1

    def artifact_share_read(self, share_id: str = "", token: str = "", mode: str = "instance") -> dict[str, Any] | None:
        """Freigabe samt Text lesen (über Kennung oder Zeichen der Adresse); abgelaufene gibt es nicht mehr."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM artifact_shares WHERE mode = ? AND " + ("id = ?" if share_id else "token = ?"), (mode, share_id or token)
            ).fetchone()
            if row is None:
                return None
            if row["expires_at"] and row["expires_at"] <= _now():
                with self._conn:
                    self._conn.execute("DELETE FROM artifact_shares WHERE id = ?", (row["id"],))
                return None
        return self._ashare(row, with_content=True)

    def artifact_share_open(self, profile_id: str, token: str) -> dict[str, Any] | None:
        """Link zu einem geteilten Artefakt öffnen (merkt sich, wer ihn geöffnet hat). ``own`` = die eigene Freigabe."""
        _require(profile_id)
        row = self.artifact_share_read(token=token, mode="instance")
        if row is None:
            return None
        row.pop("content", None)
        row["own"] = row["profile_id"] == profile_id
        if not row["own"]:
            now = _now()
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO artifact_share_access (share_id, profile_id, first_at, last_at, opens) VALUES (?, ?, ?, ?, 1) "
                    "ON CONFLICT (share_id, profile_id) DO UPDATE SET last_at = excluded.last_at, opens = opens + 1",
                    (row["id"], profile_id, now, now),
                )
        return row

    def artifact_share_has_access(self, profile_id: str, share_id: str) -> bool:
        _require(profile_id)
        with self._lock:
            return self._conn.execute("SELECT 1 FROM artifact_share_access WHERE share_id = ? AND profile_id = ?", (share_id, profile_id)).fetchone() is not None

    def artifact_shares_opened_by(self, profile_id: str) -> list[dict[str, Any]]:
        """Geteilte Artefakte anderer Personen, deren Link diese Person geöffnet hat (zuletzt geöffnete zuerst), ohne Text."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT s.*, a.first_at AS opened_at FROM artifact_share_access a JOIN artifact_shares s ON s.id = a.share_id "
                "WHERE a.profile_id = ? AND s.mode = 'instance' AND (s.expires_at IS NULL OR s.expires_at > ?) ORDER BY a.last_at DESC",
                (profile_id, _now()),
            ).fetchall()
        out = []
        for r in rows:
            item = self._ashare(r)
            item["opened_at"] = r["opened_at"]
            out.append(item)
        return out

    def artifact_share_access_remove(self, profile_id: str, share_id: str) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM artifact_share_access WHERE share_id = ? AND profile_id = ?", (share_id, profile_id))
        return cur.rowcount == 1

    def artifact_share_viewers(self, share_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT profile_id, first_at, last_at, opens FROM artifact_share_access WHERE share_id = ? ORDER BY last_at DESC", (share_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def artifact_share_count_open(self, share_id: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE artifact_shares SET opens = opens + 1 WHERE id = ?", (share_id,))

    def artifact_share_modes(self, profile_id: str) -> dict[str, list[str]]:
        """Welche Artefakte der Person gerade geteilt sind: ``{artifact_id: ['instance', 'public']}``."""
        _require(profile_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT artifact_id, mode FROM artifact_shares WHERE profile_id = ? AND (expires_at IS NULL OR expires_at > ?) ORDER BY mode", (profile_id, _now())
            ).fetchall()
        out: dict[str, list[str]] = {}
        for row in rows:
            out.setdefault(row["artifact_id"], []).append(row["mode"])
        return out

    # --- Fassungen der letzten Antwort (Antwort neu erzeugen, ``‹ 2/3 ›``) -------------------------------------------------

    VERSIONS_MAX = 10

    def _last_answer(self, profile_id: str, chat_id: str, after_id: int = 0) -> sqlite3.Row | None:
        row = self._conn.execute(
            "SELECT id, role, content, tools FROM messages WHERE chat_id = ? AND profile_id = ? ORDER BY id DESC LIMIT 1", (chat_id, profile_id)
        ).fetchone()
        return row if row and row["role"] == "assistant" and row["id"] > after_id else None

    def versions_pin(self, profile_id: str, chat_id: str, question_id: int) -> bool:
        """Vor dem Neu-Erzeugen: die jetzige letzte Antwort (gehört zu ``question_id``) als Fassung sichern.

        Liefert ``False``, wenn ``question_id`` nicht die letzte Frage ist oder keine Antwort dazu steht; dann gibt es keine Fassungen.
        """
        _require(profile_id)
        with self._lock, self._conn:
            last = self._conn.execute(
                "SELECT id, role FROM messages WHERE chat_id = ? AND profile_id = ? ORDER BY id DESC LIMIT 2", (chat_id, profile_id)
            ).fetchall()
            if len(last) != 2 or last[0]["role"] != "assistant" or last[1]["id"] != question_id or last[1]["role"] != "user":
                self._conn.execute("DELETE FROM answer_versions WHERE chat_id = ? AND profile_id = ?", (chat_id, profile_id))
                self._conn.execute("UPDATE chats SET answer_seq = NULL WHERE id = ? AND profile_id = ?", (chat_id, profile_id))
                return False
            have = self._conn.execute("SELECT COUNT(*) AS n FROM answer_versions WHERE chat_id = ? AND profile_id = ?", (chat_id, profile_id)).fetchone()["n"]
            if have == 0:
                answer = self._last_answer(profile_id, chat_id)
                self._conn.execute(
                    "INSERT INTO answer_versions (chat_id, profile_id, seq, content, tools, created_at) VALUES (?, ?, 1, ?, ?, ?)",
                    (chat_id, profile_id, answer["content"], answer["tools"], _now()),
                )
                self._conn.execute("UPDATE chats SET answer_seq = 1 WHERE id = ? AND profile_id = ?", (chat_id, profile_id))
        return True

    def versions_add(self, profile_id: str, chat_id: str, content: str, tools: list[dict] | None) -> None:
        """Die neue Antwort als weitere Fassung ablegen und auswählen (über ``VERSIONS_MAX`` fällt die älteste weg)."""
        _require(profile_id)
        with self._lock, self._conn:
            top = self._conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS s FROM answer_versions WHERE chat_id = ? AND profile_id = ?", (chat_id, profile_id)
            ).fetchone()["s"]
            if top == 0:
                return  # nichts gesichert: keine Fassungen
            self._conn.execute(
                "INSERT INTO answer_versions (chat_id, profile_id, seq, content, tools, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (chat_id, profile_id, top + 1, content, json.dumps(tools, ensure_ascii=False) if tools else None, _now()),
            )
            self._conn.execute("UPDATE chats SET answer_seq = ? WHERE id = ? AND profile_id = ?", (top + 1, chat_id, profile_id))
            self._conn.execute(
                "DELETE FROM answer_versions WHERE chat_id = ? AND profile_id = ? AND seq IN "
                "(SELECT seq FROM answer_versions WHERE chat_id = ? AND profile_id = ? ORDER BY seq DESC LIMIT -1 OFFSET ?)",
                (chat_id, profile_id, chat_id, profile_id, self.VERSIONS_MAX),
            )

    def versions_clear(self, profile_id: str, chat_id: str) -> None:
        """Alle Fassungen verwerfen (es geht weiter mit einer neuen Frage: nur die letzte Antwort hat Fassungen)."""
        _require(profile_id)
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM answer_versions WHERE chat_id = ? AND profile_id = ?", (chat_id, profile_id))
            self._conn.execute("UPDATE chats SET answer_seq = NULL WHERE id = ? AND profile_id = ? AND answer_seq IS NOT NULL", (chat_id, profile_id))

    def versions_state(self, profile_id: str, chat_id: str) -> dict[str, int] | None:
        """``{index, total}`` (ab 1) der Fassungen der letzten Antwort; ``None`` bei weniger als zwei Fassungen."""
        with self._lock:
            return self._versions_state(profile_id, chat_id)

    def _versions_state(self, profile_id: str, chat_id: str) -> dict[str, int] | None:
        rows = [r["seq"] for r in self._conn.execute("SELECT seq FROM answer_versions WHERE chat_id = ? AND profile_id = ? ORDER BY seq", (chat_id, profile_id))]
        if len(rows) < 2 or self._last_answer(profile_id, chat_id) is None:
            return None
        chat = self._conn.execute("SELECT answer_seq FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)).fetchone()
        current = chat["answer_seq"] if chat else None
        return {"index": rows.index(current) + 1 if current in rows else len(rows), "total": len(rows)}

    def versions_select(self, profile_id: str, chat_id: str, index: int) -> bool:
        """Fassung Nr. ``index`` (ab 1) zur sichtbaren letzten Antwort machen; ``False``, wenn es sie nicht gibt."""
        _require(profile_id)
        with self._lock, self._conn:
            rows = self._conn.execute(
                "SELECT seq, content, tools FROM answer_versions WHERE chat_id = ? AND profile_id = ? ORDER BY seq", (chat_id, profile_id)
            ).fetchall()
            answer = self._last_answer(profile_id, chat_id)
            if answer is None or not 1 <= index <= len(rows):
                return False
            chosen = rows[index - 1]
            self._conn.execute("UPDATE messages SET content = ?, tools = ? WHERE id = ?", (chosen["content"], chosen["tools"], answer["id"]))
            self._conn.execute("UPDATE chats SET answer_seq = ? WHERE id = ? AND profile_id = ?", (chosen["seq"], chat_id, profile_id))
        return True

    def delete_message(self, profile_id: str, chat_id: str, message_id: int) -> bool:
        """Eine Nachricht zurücknehmen (Frage ohne jede Antwort)."""
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM messages WHERE id = ? AND chat_id = ? AND profile_id = ?",
                (message_id, chat_id, profile_id),
            )
        return cur.rowcount == 1

    def cut_from(self, profile_id: str, chat_id: str, message_id: int) -> dict[str, Any] | None:
        """Eine eigene Frage und alles danach entfernen (Frage bearbeiten und neu senden).

        Liefert eine Sicherung für :meth:`restore_cut`, falls die neue Antwort scheitert; ``None``, wenn die Nachricht
        nicht existiert, nicht zum Chat und Profil gehört oder keine Frage ist. Reicht die Zusammenfassung des älteren
        Verlaufs bis in den entfernten Teil, wird sie verworfen (sie würde sonst Inhalte kennen, die es nicht mehr gibt).
        """
        _require(profile_id)
        with self._lock, self._conn:
            target = self._conn.execute(
                "SELECT role FROM messages WHERE id = ? AND chat_id = ? AND profile_id = ?",
                (message_id, chat_id, profile_id),
            ).fetchone()
            if not target or target["role"] != "user":
                return None
            rows = self._conn.execute(
                "SELECT id, role, content, created_at, attachments, tools FROM messages "
                "WHERE chat_id = ? AND profile_id = ? AND id >= ? ORDER BY id",
                (chat_id, profile_id, message_id),
            ).fetchall()
            chat = self._conn.execute(
                "SELECT summary, summary_upto FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)
            ).fetchone()
            self._conn.execute(
                "DELETE FROM messages WHERE chat_id = ? AND profile_id = ? AND id >= ?", (chat_id, profile_id, message_id)
            )
            upto = chat["summary_upto"] if chat else None
            if upto is not None and upto >= message_id:
                self._conn.execute(
                    "UPDATE chats SET summary = NULL, summary_upto = NULL WHERE id = ? AND profile_id = ?", (chat_id, profile_id)
                )
        return {"rows": [dict(r) for r in rows], "summary": chat["summary"] if chat else None, "upto": upto}

    def restore_cut(self, profile_id: str, chat_id: str, backup: dict[str, Any]) -> None:
        """Die mit :meth:`cut_from` entfernten Nachrichten (mit ihren alten Nummern) und die Zusammenfassung zurückholen."""
        _require(profile_id)
        with self._lock, self._conn:
            for row in backup["rows"]:
                self._conn.execute(
                    "INSERT OR IGNORE INTO messages (id, chat_id, profile_id, role, content, created_at, attachments, tools) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (row["id"], chat_id, profile_id, row["role"], row["content"], row["created_at"], row["attachments"], row["tools"]),
                )
            if backup.get("summary"):
                self._conn.execute(
                    "UPDATE chats SET summary = ?, summary_upto = ? WHERE id = ? AND profile_id = ?",
                    (backup["summary"], backup["upto"], chat_id, profile_id),
                )

    def add_exchange(
        self,
        profile_id: str,
        chat_id: str,
        user_content: str,
        assistant_content: str,
        attachments: list[dict] | None = None,
    ) -> bool:
        """Frage und Antwort gemeinsam speichern (alles oder nichts).

        ``attachments`` = nur Angaben zu den Dateien (Name, Art, Größe), nie deren Inhalt.
        """
        _require(profile_id)
        now = _now()
        with self._lock, self._conn:
            owned = self._conn.execute(
                "SELECT 1 FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)
            ).fetchone()
            if not owned:
                return False
            files = json.dumps(attachments, ensure_ascii=False) if attachments else None
            for role, content in (("user", user_content), ("assistant", assistant_content)):
                if content:
                    self._conn.execute(
                        "INSERT INTO messages (chat_id, profile_id, role, content, created_at, attachments) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (chat_id, profile_id, role, content, now, files if role == "user" else None),
                    )
            # Neue Antwort = ungelesen, bis eine Oberfläche sie angezeigt und den Status zurückgesetzt hat.
            self._conn.execute(
                "UPDATE chats SET updated_at = ?, archived_at = NULL, unread = CASE WHEN ? THEN 1 ELSE unread END "
                "WHERE id = ? AND profile_id = ?",
                (now, 1 if assistant_content else 0, chat_id, profile_id),
            )
        return True

    def list_messages(self, profile_id: str, chat_id: str) -> list[dict[str, Any]] | None:
        _require(profile_id)
        with self._lock:
            owned = self._conn.execute(
                "SELECT 1 FROM chats WHERE id = ? AND profile_id = ?", (chat_id, profile_id)
            ).fetchone()
            if not owned:
                return None
            rows = self._conn.execute(
                "SELECT m.id, m.role, m.content, m.created_at, m.attachments, m.tools, "
                "(c.summary_upto IS NOT NULL AND m.id <= c.summary_upto) AS summarized "
                "FROM messages m JOIN chats c ON c.id = m.chat_id AND c.profile_id = m.profile_id "
                "WHERE m.chat_id = ? AND m.profile_id = ? ORDER BY m.id",
                (chat_id, profile_id),
            ).fetchall()
        messages = [
            {**{k: v for k, v in dict(r).items() if k != "tools"}, "summarized": bool(r["summarized"]),
             "attachments": _attachments(r["attachments"]), "tools": _tools(r["tools"])}
            for r in rows
        ]
        if messages and messages[-1]["role"] == "assistant":
            with self._lock:
                state = self._versions_state(profile_id, chat_id)
            if state:
                messages[-1]["variant"] = state  # Fassungen der letzten Antwort: {index, total}
        self._mark_files(profile_id, messages, chat_id)
        return messages

    def _mark_attached_images(self, profile_id: str, chat_id: str, messages: list[dict[str, Any]]) -> None:
        """Angehängte Bilder in Nutzernachrichten: ``file_id`` der abgelegten Kopie, ``gone`` wenn sie abgelaufen oder gelöscht ist.

        Nachrichten aus der Zeit vor der Verknüpfung kennen keine Kennung: Ihre Bilder werden über den Namen einer in diesem Chat
        angehängten Kopie gefunden, die kurz nach der Nachricht abgelegt wurde (soweit sie noch aufbewahrt wird)."""
        pending = [(m, a) for m in messages if m["role"] == "user" for a in m["attachments"] if a["kind"] == "image"]
        if not pending:
            return
        with self._lock:
            alive = {
                r["id"]: dict(r) for r in self._conn.execute(
                    "SELECT id, name, created_at FROM outfiles WHERE profile_id = ? AND chat_id = ? AND origin = 'attached' AND mime LIKE 'image/%' AND expires_at > ?",
                    (profile_id, chat_id, _now()),
                )
            }
        linked = {a["file_id"] for _m, a in pending if a.get("file_id")}
        free = [f for f in alive.values() if f["id"] not in linked]

        def stamp(value: str) -> float | None:
            try:
                return datetime.fromisoformat(value).timestamp()
            except ValueError:
                return None

        for m, att in pending:
            if att.get("file_id"):
                att["gone"] = att["file_id"] not in alive or not self._outfile_path(att["file_id"]).is_file()
                continue
            sent = stamp(m["created_at"])
            best = None
            for f in free:
                made = stamp(f["created_at"])
                if f["name"] != att["name"] or sent is None or made is None or not 0 <= made - sent <= 300:
                    continue
                if best is None or made < stamp(best["created_at"]):
                    best = f
            if best is not None:
                free.remove(best)
                if self._outfile_path(best["id"]).is_file():
                    att["file_id"] = best["id"]

    def _mark_files(self, profile_id: str, messages: list[dict[str, Any]], chat_id: str | None = None) -> None:
        """Bei Dateikarten vermerken, ob die Datei noch abrufbar ist (``gone``: abgelaufen oder gelöscht)."""
        if chat_id:
            self._mark_attached_images(profile_id, chat_id, messages)
        wanted = {t["file"]["id"] for m in messages for t in m["tools"] if "file" in t}
        if not wanted:
            return
        now = _now()
        marks = ",".join("?" * len(wanted))
        with self._lock:
            alive = {r["id"] for r in self._conn.execute(
                f"SELECT id FROM outfiles WHERE profile_id = ? AND expires_at > ? AND id IN ({marks})", (profile_id, now, *wanted)
            )}
        for m in messages:
            for t in m["tools"]:
                if "file" in t:
                    t["file"]["gone"] = t["file"]["id"] not in alive or not self._outfile_path(t["file"]["id"]).is_file()

    def get_summary(self, profile_id: str, chat_id: str) -> tuple[str | None, int | None]:
        """Zusammenfassung des älteren Verlaufs und die letzte darin enthaltene Nachrichten-ID."""
        _require(profile_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT summary, summary_upto FROM chats WHERE id = ? AND profile_id = ?",
                (chat_id, profile_id),
            ).fetchone()
        if not row or not row["summary"]:
            return None, None
        return row["summary"], row["summary_upto"]

    def set_summary(self, profile_id: str, chat_id: str, summary: str, upto: int) -> bool:
        _require(profile_id)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE chats SET summary = ?, summary_upto = ? WHERE id = ? AND profile_id = ?",
                (summary, upto, chat_id, profile_id),
            )
        return cur.rowcount == 1
