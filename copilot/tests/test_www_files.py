"""ha_files: Dateien im www-Ordner, streng auf diesen Ordner begrenzt; dazu die Sperre gegen Dateiverweise im Nachrichtentext."""
import json
import os
import pathlib

import pytest
import yaml

from app import www_files
from app.backend import ClaudeSdkBackend
from app.ha_tools import APPROVAL_MAX_CHARS, HaToolbox, ToolError
from test_ha_tools import Asker, FakeHa, run, tool

CARD = "class A extends HTMLElement {\n  title = 'Kalender';\n}\ncustomElements.define('doralab-kalender', A);\n"


class ResHa(FakeHa):
    async def call(self, command):
        if command["type"] == "lovelace/resources":
            return [{"id": "e00f", "type": "module", "url": "/local/doralab/kalender-card.js?v=2"}]
        return await super().call(command)


class Card(Asker):
    """Merkt sich auch den Text der Freigabekarte."""

    async def __call__(self, label, details, offer_chat):
        self.asked.append((label, details, offer_chat))
        return self.answer


@pytest.fixture
def home(tmp_path):
    """Ein Konfigurationsordner wie in Home Assistant, mit Geheimnissen außerhalb von www."""
    config = tmp_path / "homeassistant"
    (config / "www" / "doralab").mkdir(parents=True)
    (config / "www" / "community" / "mushroom").mkdir(parents=True)
    (config / "secrets.yaml").write_text("wlan: GEHEIM\n")
    (config / "www" / "doralab" / "kalender-card.js").write_text(CARD)
    (config / "www" / "community" / "mushroom" / "mushroom.js").write_text("// hacs\n")
    return config


def box(home, tmp_path, level="write", asker=None, **kw):
    kw.setdefault("confirm_writes", True)
    kw.setdefault("force_confirm", False)
    return HaToolbox(
        ResHa(), level, limit_to_exposed=False, ask=asker or Asker("allow"), record=lambda e: None,
        allow_chat=lambda: None, backup_dir=tmp_path / "sicherungen", www_dir=home / "www",
        chat_allowed=kw.pop("chat_allowed", lambda: False), **kw,
    )


def files(home, tmp_path, **kw):
    return tool(box(home, tmp_path, **kw), "ha_files")


def card(home):
    return home / "www" / "doralab" / "kalender-card.js"


def test_only_write_level_gets_the_tool(home, tmp_path):
    for level in ("read", "execute"):
        assert "ha_files" not in [s.name for s in box(home, tmp_path, level=level).specs()]
        with pytest.raises(ToolError, match="Berechtigung"):
            run(box(home, tmp_path, level=level).files({"action": "list"}))
    assert "ha_files" in [s.name for s in box(home, tmp_path).specs()]


def test_list_search_and_read_by_resource_address(home, tmp_path):
    tool_ = files(home, tmp_path)
    listed = run(tool_({"action": "list"}))
    assert "/local/doralab/kalender-card.js" in listed and "secrets" not in listed
    assert listed.index("doralab") < listed.index("community")  # eigene Dateien zuerst
    assert '"gesamt":1' in run(tool_({"action": "list", "path": "/local/doralab/"}))
    assert "/local/doralab/kalender-card.js" in run(tool_({"action": "search", "query": "Kalender"}))
    assert "GEHEIM" not in run(tool_({"action": "search", "query": "GEHEIM"})).split('"dateien"')[1]
    out = run(tool_({"action": "read", "path": "/local/doralab/kalender-card.js?v=2"}))
    assert "class A extends" in out and '"e00f"' in out


@pytest.mark.parametrize("path", [
    "../secrets.yaml", "/local/../secrets.yaml", "/local/%2e%2e/secrets.yaml", "/local/%2E%2E%2Fsecrets.yaml",
    "doralab/../../secrets.yaml", "/homeassistant/secrets.yaml", "/etc/passwd.txt", "/config/secrets.yaml",
    ".storage/auth.json", "doralab\\..\\..\\secrets.yaml", "doralab//x.js", "x\x00.js", "", "/local/",
])
def test_paths_outside_www_are_refused(home, tmp_path, path):
    asker = Asker("allow")
    tool_ = files(home, tmp_path, asker=asker)
    for call in ({"action": "read"}, {"action": "create", "content": "x"}, {"action": "update", "content": "x"}):
        with pytest.raises(ToolError):
            run(tool_({**call, "path": path}))
    assert not asker.asked and (home / "secrets.yaml").read_text() == "wlan: GEHEIM\n"


def test_links_are_never_followed(home, tmp_path):
    www = home / "www"
    os.symlink(home / "secrets.yaml", www / "link.yaml")
    os.symlink(home, www / "ordner")
    os.link(home / "secrets.yaml", www / "hart.yaml")
    os.symlink(home / "fehlt.yaml", www / "tot.yaml")
    tool_ = files(home, tmp_path)
    for path in ("link.yaml", "ordner/secrets.yaml", "hart.yaml", "tot.yaml"):
        for call in ({"action": "read"}, {"action": "create", "content": "x"}, {"action": "update", "content": "x"}):
            with pytest.raises(ToolError):
                run(tool_({**call, "path": path}))
    with pytest.raises(ToolError):
        run(tool_({"action": "list", "path": "ordner"}))
    listed = run(tool_({"action": "list"}))
    assert "link.yaml" not in listed and "ordner" not in listed
    assert "GEHEIM" not in run(tool_({"action": "search", "query": "wlan:"})).split('"dateien"')[1]
    assert (home / "secrets.yaml").read_text() == "wlan: GEHEIM\n" and not (home / "fehlt.yaml").exists()


def test_www_itself_must_not_be_a_link(home, tmp_path):
    other = tmp_path / "fremd"
    os.symlink(home, other)
    with pytest.raises(www_files.WwwError, match="www-Ordner"):
        www_files.WwwFolder(other).listing()


def test_update_asks_with_diff_backs_up_and_names_the_resource(home, tmp_path):
    asker = Card("allow")
    os.chmod(card(home), 0o640)
    out = run(files(home, tmp_path, asker=asker)({"action": "update", "path": "doralab/kalender-card.js", "edits": [{"old": "'Kalender'", "new": "'Termine'"}]}))
    assert card(home).read_text() == CARD.replace("'Kalender'", "'Termine'")
    assert card(home).stat().st_mode & 0o777 == 0o640
    label, details, offer_chat = asker.asked[0]
    assert label == "Datei ändern: /local/doralab/kalender-card.js" and offer_chat is False
    assert "-  title = 'Kalender';" in details and "+  title = 'Termine';" in details and "ohne Anmeldung" in details
    assert "stimmt mit dem Gewollten überein" in out and "url=/local/doralab/kalender-card.js?v=3" in out
    saved = list((tmp_path / "sicherungen").glob("*-www-doralab_kalender-card.js.json"))
    assert json.loads(saved[0].read_text())["content"] == CARD
    assert sorted(p.name for p in card(home).parent.iterdir()) == ["kalender-card.js"]  # keine Reste in www


def test_always_asks_even_without_confirmations_or_after_allow_chat(home, tmp_path):
    asker = Asker("deny")
    out = run(files(home, tmp_path, asker=asker, confirm_writes=False, chat_allowed=lambda: True)({"action": "update", "path": "doralab/kalender-card.js", "content": "neu\n"}))
    assert "abgelehnt" in out and asker.asked and card(home).read_text() == CARD
    assert not (tmp_path / "sicherungen").exists()


def test_create_new_file_in_new_folder_only_after_approval(home, tmp_path):
    asker = Asker("deny")
    run(files(home, tmp_path, asker=asker)({"action": "create", "path": "/local/neu/karte.js", "content": "// neu\n"}))
    assert not (home / "www" / "neu").exists()
    out = run(files(home, tmp_path)({"action": "create", "path": "/local/neu/karte.js", "content": "// neu\n"}))
    assert (home / "www" / "neu" / "karte.js").read_text() == "// neu\n" and "lovelace/resources/create" in out
    with pytest.raises(ToolError, match="gibt es schon"):
        run(files(home, tmp_path)({"action": "create", "path": "neu/karte.js", "content": "x"}))
    with pytest.raises(ToolError, match="gibt es nicht"):
        run(files(home, tmp_path)({"action": "update", "path": "neu/andere.js", "content": "x"}))


def test_refused_changes(home, tmp_path):
    asker = Asker("allow")
    tool_ = files(home, tmp_path, asker=asker)
    path = "doralab/kalender-card.js"
    for args, message in (
        ({"path": "community/mushroom/mushroom.js", "content": "x"}, "HACS"),
        ({"path": "doralab/bild.png", "content": "x"}, "Textdateien"),
        ({"path": path, "edits": [{"old": "fehlt", "new": "x"}]}, "0-mal"),
        ({"path": path, "content": CARD}, "ändert nichts"),
        ({"path": path, "content": "x" * (www_files.MAX_BYTES + 1)}, "zu groß"),
        ({"path": path, "content": "x\n" * APPROVAL_MAX_CHARS}, "vollständig zu zeigen"),
        ({"path": path}, "Genau eines"),
    ):
        with pytest.raises(ToolError, match=message):
            run(tool_({"action": "update", **args}))
    (home / "www" / "doralab" / "kalender-card.js.gz").write_bytes(b"x")
    with pytest.raises(ToolError, match="gepackte Fassung"):
        run(tool_({"action": "update", "path": path, "content": "x"}))
    assert not asker.asked and card(home).read_text() == CARD


def test_nothing_is_written_if_the_file_changed_while_waiting(home, tmp_path):
    class Meanwhile(Card):
        async def __call__(self, label, details, offer_chat):
            card(home).write_text("von Hand geändert\n")
            return "allow"

    with pytest.raises(ToolError, match="inzwischen geändert"):
        run(files(home, tmp_path, asker=Meanwhile("allow"))({"action": "update", "path": "doralab/kalender-card.js", "content": "neu\n"}))
    assert card(home).read_text() == "von Hand geändert\n"


def test_nothing_is_overwritten_without_a_backup(home, tmp_path):
    (tmp_path / "sicherungen").write_text("kein Ordner")
    with pytest.raises(ToolError, match="nicht sichern"):
        run(files(home, tmp_path)({"action": "update", "path": "doralab/kalender-card.js", "content": "neu\n"}))
    assert card(home).read_text() == CARD


def test_windows_line_endings_stay_and_hidden_characters_show(home, tmp_path):
    card(home).write_bytes(CARD.replace("\n", "\r\n").encode())
    asker = Card("allow")
    run(files(home, tmp_path, asker=asker)({"action": "update", "path": "doralab/kalender-card.js", "edits": [{"old": "{\n  title = 'Kalender';", "new": "{\n  title = '‮Kalender';"}]}))
    data = card(home).read_bytes()
    assert b"\r\n" in data and data.count(b"\n") == data.count(b"\r\n")
    assert "\\u202e" in asker.asked[0][1] and "‮" not in asker.asked[0][1]


def test_claude_process_does_not_expand_file_references(tmp_path):
    """Das CLI darf keine Dateien selbst an eine Anfrage hängen; Dateien gibt es nur über die geprüften Werkzeuge."""
    backend = ClaudeSdkBackend("token", "claude-sonnet-5-5", tmp_path)
    for kwargs in ({}, {"web": True}):
        assert backend._options("low", **kwargs).env["CLAUDE_CODE_DISABLE_FILE_MENTIONS"] == "1"


def test_addon_maps_the_config_folder():
    config = yaml.safe_load((pathlib.Path(__file__).parent.parent / "config.yaml").read_text(encoding="utf-8"))
    assert config["map"] == ["app_config:rw", "homeassistant_config:rw"]
