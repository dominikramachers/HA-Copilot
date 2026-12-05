"""Bilder bleiben in Chats länger als andere Dateien (Option images.keep_days, Standard 30 Tage)."""
from datetime import datetime, timedelta, timezone

import pytest

import conftest  # noqa: F401  (Kurzschreibweise der Tests vor der Konfiguration laden)
from app.config import ConfigError, parse_settings

from tests.test_outbox import RAW  # noqa: E402


def _expires(store, file_id):
    row = store._conn.execute("SELECT created_at, expires_at FROM outfiles WHERE id = ?", (file_id,)).fetchone()
    return datetime.fromisoformat(row["expires_at"]) - datetime.fromisoformat(row["created_at"])


def _chat(store):
    return store.create_chat("adm01", "Bilder", None)["id"]


def test_default_is_thirty_days_and_validated():
    assert parse_settings(RAW, frozenset()).image_keep_days == 30
    assert parse_settings({**RAW, "image_keep_days": 90}, frozenset()).image_keep_days == 90
    for bad in (0, 366, "viel"):
        with pytest.raises(ConfigError):
            parse_settings({**RAW, "image_keep_days": bad}, frozenset())


def test_images_outlive_other_files(store):
    chat = _chat(store)
    store.image_keep_days = 30
    img = store.outfile_add("adm01", chat, "a.png", "image/png", b"x", 14)
    doc = store.outfile_add("adm01", chat, "a.pdf", "application/pdf", b"x", 14)
    assert _expires(store, img["id"]).days >= 29
    assert _expires(store, doc["id"]).days in (13, 14)


def test_setting_below_file_days_does_not_shorten(store):
    chat = _chat(store)
    store.image_keep_days = 7
    img = store.outfile_add("adm01", chat, "a.png", "image/png", b"x", 14)
    assert _expires(store, img["id"]).days in (13, 14)


def test_existing_images_are_extended_never_shortened(store):
    chat = _chat(store)
    store.image_keep_days = 1
    img = store.outfile_add("adm01", chat, "a.png", "image/png", b"x", 14)
    doc = store.outfile_add("adm01", chat, "a.pdf", "application/pdf", b"x", 14)
    assert store.outfile_extend_images(60) == 1
    assert _expires(store, img["id"]).days >= 59
    assert _expires(store, doc["id"]).days in (13, 14)
    assert store.outfile_extend_images(10) == 0  # kürzer: unverändert
    assert _expires(store, img["id"]).days >= 59


def test_expired_images_are_not_revived(store):
    chat = _chat(store)
    img = store.outfile_add("adm01", chat, "a.png", "image/png", b"x", 14)
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
    store._conn.execute("UPDATE outfiles SET expires_at = ? WHERE id = ?", (past, img["id"]))
    store._conn.commit()
    assert store.outfile_extend_images(365) == 0
