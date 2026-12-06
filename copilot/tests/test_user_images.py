"""Bilder, die die Person anhängt, bleiben im Chat sichtbar (Aufbewahrung wie bei Bildern der KI, Option images.keep_days)."""
import base64
import json
import subprocess
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import attachments as att
from tests.conftest import ADM01, DORA, as_user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 40
APP_JS = Path(__file__).resolve().parents[1] / "app" / "static" / "app.js"
MARKDOWN_JS = Path(__file__).resolve().parents[1] / "app" / "static" / "markdown.js"


def _send(client, chat_id, text, files):
    body = {"content": text, "files": [{"name": n, "data": base64.b64encode(d).decode()} for n, d in files]}
    return client.post(f"/api/chats/{chat_id}/send", json=body, headers=as_user(ADM01, True))


def _messages(client, chat_id):
    return client.get(f"/api/chats/{chat_id}/messages", headers=as_user(ADM01)).json()


def _chat(client):
    return client.post("/api/chats", json={}, headers=as_user(ADM01, True)).json()["id"]


# ---------------------------------------------------------------- Ablegen


def test_persist_keeps_display_copy_without_telling_the_ai(store):
    chat = store.create_chat("adm01", "Bilder", None)["id"]
    files = att.parse([("a.png", base64.b64encode(PNG).decode()), ("b.txt", base64.b64encode(b"hallo").decode())])
    ids: dict[int, str] = {}
    stored, skipped = att.persist(store, "adm01", chat, files, 14, 10**9, keep_images=False, keep_files=False, display_images=True, ids=ids)
    assert list(ids) == [0]  # nur das Bild; die Textdatei wird mit keep_files=False nicht abgelegt
    assert stored == []  # die KI erfährt nichts von der Anzeigekopie als Datei
    assert skipped == ["a.png (Bild: ansehen ja, bearbeiten nein)"]  # und gilt weiter als nicht bearbeitbar
    assert store.outfile_open("adm01", ids[0]) is not None


def test_persist_without_display_images_stores_nothing(store):
    chat = store.create_chat("adm01", "Bilder", None)["id"]
    files = att.parse([("a.png", base64.b64encode(PNG).decode())])
    ids: dict[int, str] = {}
    att.persist(store, "adm01", chat, files, 14, 10**9, ids=ids)
    assert ids == {} and store.outfile_list("adm01", chat) == []


def test_display_copy_follows_the_image_retention_setting(store):
    chat = store.create_chat("adm01", "Bilder", None)["id"]
    store.image_keep_days = 30
    files = att.parse([("a.png", base64.b64encode(PNG).decode())])
    ids: dict[int, str] = {}
    att.persist(store, "adm01", chat, files, 14, 10**9, display_images=True, ids=ids)
    row = store._conn.execute("SELECT created_at, expires_at FROM outfiles WHERE id = ?", (ids[0],)).fetchone()
    assert (datetime.fromisoformat(row["expires_at"]) - datetime.fromisoformat(row["created_at"])).days >= 29


# ---------------------------------------------------------------- Senden und Neuladen


def test_sent_image_survives_reload_and_can_be_fetched(client, store):
    chat = _chat(client)
    assert _send(client, chat, "Was siehst du?", [("foto.png", PNG)]).status_code == 200
    image = _messages(client, chat)[0]["attachments"][0]
    assert image["kind"] == "image" and image["gone"] is False and len(image["file_id"]) == 32
    got = client.get(f"/api/files/{image['file_id']}", headers=as_user(ADM01))
    assert got.status_code == 200 and got.content == PNG


def test_each_image_of_a_message_gets_its_own_copy(client):
    chat = _chat(client)
    _send(client, chat, "Zwei Bilder", [("image.png", PNG), ("image.png", JPEG)])
    a, b = _messages(client, chat)[0]["attachments"]
    assert a["file_id"] != b["file_id"]
    assert client.get(f"/api/files/{a['file_id']}", headers=as_user(ADM01)).content == PNG
    assert client.get(f"/api/files/{b['file_id']}", headers=as_user(ADM01)).content == JPEG


def test_expired_image_is_marked_gone(client, store):
    chat = _chat(client)
    _send(client, chat, "Bild", [("foto.png", PNG)])
    file_id = _messages(client, chat)[0]["attachments"][0]["file_id"]
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
    store._conn.execute("UPDATE outfiles SET expires_at = ? WHERE id = ?", (past, file_id))
    store._conn.commit()
    image = _messages(client, chat)[0]["attachments"][0]
    assert image["gone"] is True and image["file_id"] == file_id
    assert client.get(f"/api/files/{file_id}", headers=as_user(ADM01)).status_code == 404


def test_deleting_the_chat_removes_the_copies(client, store):
    chat = _chat(client)
    _send(client, chat, "Bild", [("foto.png", PNG)])
    file_id = _messages(client, chat)[0]["attachments"][0]["file_id"]
    assert client.delete(f"/api/chats/{chat}", headers=as_user(ADM01, True)).status_code in (200, 204)
    assert client.get(f"/api/files/{file_id}", headers=as_user(ADM01)).status_code == 404


def test_other_profile_cannot_fetch_the_copy(client, store):
    chat = _chat(client)
    _send(client, chat, "Bild", [("foto.png", PNG)])
    file_id = _messages(client, chat)[0]["attachments"][0]["file_id"]
    assert client.get(f"/api/files/{file_id}", headers=as_user(DORA)).status_code == 404


def test_shared_chat_does_not_carry_image_ids(store):
    chat = store.create_chat("adm01", "Bilder", None)["id"]
    message = store.add_message("adm01", chat, "user", "Schau", [{"name": "a.png", "kind": "image", "size": 3}])
    store.message_link_files("adm01", chat, message["id"], {0: "a" * 32})
    _title, shared = store.share_snapshot("adm01", chat)
    assert "a" * 32 not in json.dumps(shared)


# ---------------------------------------------------------------- ältere Nachrichten


def _old_message(store, name="foto.png", delay=2):
    """Nachricht aus der Zeit vor der Verknüpfung: Kopie liegt im Chat, die Nachricht kennt keine Kennung."""
    chat = store.create_chat("adm01", "Alt", None)["id"]
    message = store.add_message("adm01", chat, "user", "Schau", [{"name": name, "kind": "image", "size": 3}])
    copy = store.outfile_add("adm01", chat, name, "image/png", b"abc", 14, "attached")
    sent = datetime.fromisoformat(message["created_at"])
    store._conn.execute("UPDATE outfiles SET created_at = ? WHERE id = ?", ((sent + timedelta(seconds=delay)).isoformat(timespec="seconds"), copy["id"]))
    store._conn.commit()
    return chat, copy


def test_older_messages_find_their_copy_by_name_and_time(store):
    chat, copy = _old_message(store)
    attachment = store.list_messages("adm01", chat)[0]["attachments"][0]
    assert attachment["file_id"] == copy["id"]


def test_older_messages_do_not_pick_a_copy_from_another_time(store):
    chat, _copy = _old_message(store, delay=3600)
    assert "file_id" not in store.list_messages("adm01", chat)[0]["attachments"][0]


def test_same_name_twice_matches_each_message_once(store):
    chat = store.create_chat("adm01", "Alt", None)["id"]
    ids = []
    for _ in range(2):
        message = store.add_message("adm01", chat, "user", "Schau", [{"name": "image.png", "kind": "image", "size": 3}])
        copy = store.outfile_add("adm01", chat, "image.png", "image/png", b"abc", 14, "attached")
        ids.append((message, copy))
    # Zeitstempel eindeutig machen (Tests laufen in derselben Sekunde)
    base = datetime.fromisoformat(ids[0][0]["created_at"])
    for n, (message, copy) in enumerate(ids):
        store._conn.execute("UPDATE messages SET created_at = ? WHERE id = ?", ((base + timedelta(seconds=n * 100)).isoformat(timespec="seconds"), message["id"]))
        store._conn.execute("UPDATE outfiles SET created_at = ? WHERE id = ?", ((base + timedelta(seconds=n * 100 + 1)).isoformat(timespec="seconds"), copy["id"]))
    store._conn.commit()
    found = [m["attachments"][0].get("file_id") for m in store.list_messages("adm01", chat)]
    assert found == [ids[0][1]["id"], ids[1][1]["id"]]


# ---------------------------------------------------------------- Oberfläche (Quelltext)


def test_frontend_loads_saved_copy_after_reload():
    source = APP_JS.read_text(encoding="utf-8")
    assert "imageUrl({ id: file.file_id })" in source  # Karte unter der Nachricht
    assert "imageUrl({ id: f.file_id })" in source  # Vollbild
    assert "f.file_id && !f.gone" in source and "file.file_id && !file.gone" in source  # abgelaufen: keine Anfrage, nur der Hinweis
    assert "Das Bild liegt nicht mehr vor. Es wurde nur für die Antwort der KI verwendet." in source  # Nachrichten ohne Kopie wie bisher
