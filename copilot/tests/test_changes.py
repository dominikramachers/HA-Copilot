"""Protokoll der Änderungen der KI: festhalten, vergleichen, zurücknehmen, Rechte."""
import pytest
from fastapi.testclient import TestClient

from app.changes import ChangeError, Journal, diff_lines
from app.config import parse_settings
from app.ha_client import HaApiError
from app.main import build_ingress_app
from app.www_files import WwwError, WwwFolder

from conftest import ADM01, DORA, RAW, FakeBackend, as_user
from test_ha_tools import Asker, run, tool
from app.ha_tools import HaToolbox


class Ha:
    enabled = True

    def __init__(self):
        self.configs = {("automation", "a1"): {"alias": "Alt", "mode": "single"}}
        self.dashboards = {}
        self.resources = []
        self.next_resource = 1
        self.broken = False

    async def rest(self, method, path, body=None):
        if self.broken:
            raise HaApiError(f"{method} {path}: ConnectError")
        kind, ident = path.split("/")[2], path.split("/")[4]
        if method == "GET":
            if (kind, ident) not in self.configs:
                raise HaApiError(f"{method} {path}: HTTP 404 ")
            return self.configs[(kind, ident)]
        if method == "DELETE":
            del self.configs[(kind, ident)]
        else:
            self.configs[(kind, ident)] = {**body, "id": ident}  # HA ergänzt die Kennung
        return {}

    async def call(self, command, timeout=None):
        kind, path = command["type"], command.get("url_path", "")
        if kind == "lovelace/config":
            if path not in self.dashboards:
                raise HaApiError(f"{kind}: config_not_found")
            return self.dashboards[path]
        if kind == "lovelace/config/save":
            self.dashboards[path] = command["config"]
        elif kind == "lovelace/config/delete":
            del self.dashboards[path]
        elif kind == "lovelace/resources":
            return list(self.resources)
        elif kind == "lovelace/resources/create":
            row = {"id": f"r{self.next_resource}", "type": command["res_type"], "url": command["url"]}
            self.next_resource += 1
            self.resources.append(row)
            return row
        elif kind == "input_boolean/create":
            return {"id": "urlaub"}
        else:
            return []

    async def admin_ids(self):
        return frozenset()


def toolbox(ha, journal, tmp_path, chat_id="c1"):
    async def note(**entry):
        await journal.record("dora", "Dora", chat_id, **entry)

    return HaToolbox(
        ha, "write", limit_to_exposed=False, confirm_writes=False, force_confirm=False, ask=Asker(), record=lambda e: None,
        chat_allowed=lambda: True, allow_chat=lambda: None, backup_dir=tmp_path / "backup", www_dir=tmp_path / "www", journal=note,
    )


@pytest.fixture
def setup(store, tmp_path):
    (tmp_path / "www").mkdir()
    ha = Ha()
    journal = Journal(store, ha, tmp_path / "www")
    return ha, journal, toolbox(ha, journal, tmp_path), tmp_path


def test_changed_automation_can_be_undone_and_redone(setup):
    ha, journal, box, _ = setup
    run(tool(box, "ha_save_config")({"kind": "automation", "id": "a1", "config": {"alias": "Neu", "mode": "single"}}))
    [entry] = journal.entries()
    assert (entry["kind"], entry["action"], entry["name"], entry["chat_id"], entry["undoable"]) == ("automation", "changed", "Neu", "c1", 1)
    view = run(journal.compare(entry["id"]))
    assert any(line.startswith("-") and "Alt" in line for line in view["lines"]) and view["changed_since"] is False
    run(journal.undo(entry["id"], "adm01", "Admin"))
    assert ha.configs[("automation", "a1")]["alias"] == "Alt"
    undo, first = journal.entries()
    assert undo["action"] == "undo" and first["undone_by"] == "Admin"
    with pytest.raises(ChangeError):
        run(journal.undo(first["id"], "adm01", "Admin"))
    run(journal.undo(undo["id"], "adm01", "Admin"))
    assert ha.configs[("automation", "a1")]["alias"] == "Neu"


def test_created_is_deleted_and_deleted_comes_back(setup):
    ha, journal, box, _ = setup
    run(tool(box, "ha_save_config")({"kind": "script", "id": "s1", "config": {"alias": "Gute Nacht"}}))
    run(journal.undo(journal.entries()[0]["id"], "dora", "Dora"))
    assert ("script", "s1") not in ha.configs
    run(tool(box, "ha_delete_config")({"kind": "automation", "id": "a1"}))
    assert journal.entries()[0]["action"] == "deleted"
    run(journal.undo(journal.entries()[0]["id"], "dora", "Dora"))
    assert ha.configs[("automation", "a1")]["alias"] == "Alt"


def test_later_edit_by_someone_else_needs_force(setup):
    ha, journal, box, _ = setup
    run(tool(box, "ha_save_config")({"kind": "automation", "id": "a1", "config": {"alias": "Neu"}}))
    ha.configs[("automation", "a1")] = {"alias": "Von Hand"}
    entry = journal.entries()[0]["id"]
    assert run(journal.compare(entry))["changed_since"] is True
    with pytest.raises(ChangeError) as error:
        run(journal.undo(entry, "dora", "Dora"))
    assert error.value.code == "changed_since" and ha.configs[("automation", "a1")]["alias"] == "Von Hand"
    run(journal.undo(entry, "dora", "Dora", force=True))
    assert ha.configs[("automation", "a1")]["alias"] == "Alt"


def test_unreadable_old_version_is_never_undoable(setup):
    ha, journal, box, _ = setup
    original = ha.rest

    async def flaky(method, path, body=None):
        if method == "GET":
            raise HaApiError("GET: ReadTimeout")
        return await original(method, path, body)

    ha.rest = flaky
    run(tool(box, "ha_save_config")({"kind": "automation", "id": "a1", "config": {"alias": "Neu"}}))
    [entry] = journal.entries()
    assert entry["action"] == "changed" and not entry["undoable"]


def test_dashboard_without_stored_config_returns_to_automatic(setup):
    ha, journal, box, _ = setup
    run(tool(box, "ha_save_dashboard")({"url_path": "neu-dash", "config": {"views": [{"title": "A"}]}}))
    run(journal.undo(journal.entries()[0]["id"], "dora", "Dora"))
    assert "neu-dash" not in ha.dashboards


def test_new_file_and_resource_are_removed(setup):
    ha, journal, box, tmp_path = setup
    run(tool(box, "ha_files")({"action": "create", "path": "/local/karte.js", "content": "eins"}))
    run(tool(box, "ha_files")({"action": "update", "path": "/local/karte.js", "content": "zwei"}))
    run(tool(box, "ha_ws")({"type": "lovelace/resources/create", "data": {"res_type": "module", "url": "/local/karte.js"}}))
    resource, changed, created = journal.entries()
    assert (resource["kind"], resource["action"]) == ("resource", "created") and created["action"] == "created"
    run(journal.undo(changed["id"], "dora", "Dora"))
    assert (tmp_path / "www" / "karte.js").read_text() == "eins"
    run(journal.undo(created["id"], "dora", "Dora", force=True))
    assert not (tmp_path / "www" / "karte.js").exists()


def test_other_commands_are_listed_without_undo(setup):
    _, journal, box, _ = setup
    run(tool(box, "ha_ws")({"type": "input_boolean/create", "data": {"name": "Urlaub"}}))
    run(tool(box, "ha_ws")({"type": "lovelace/resources"}))  # nur gelesen
    [entry] = journal.entries()
    assert (entry["kind"], entry["action"], entry["name"], entry["undoable"]) == ("other", "other", "input_boolean/create: Urlaub", 0)
    with pytest.raises(ChangeError):
        run(journal.undo(entry["id"], "dora", "Dora"))


def test_only_the_newest_entries_are_kept(store):
    for n in range(5):
        store.change_add(
            {"ts": n, "profile_id": "dora", "actor": "D", "chat_id": "", "kind": "other", "action": "other", "ident": "", "name": str(n),
             "before": None, "after": b"x" * 10, "undoable": False}, keep=3, keep_bytes=25,
        )
    assert [e["name"] for e in store.change_list()] == ["4", "3"]


def test_delete_in_www_needs_the_expected_content(tmp_path):
    (tmp_path / "a.txt").write_text("alt")
    with pytest.raises(WwwError):
        WwwFolder(tmp_path).delete("a.txt", b"anders")
    assert (tmp_path / "a.txt").exists()


def test_diff_marks_both_sides():
    lines, cut = diff_lines("automation", {"alias": "Alt"}, {"alias": "Neu"})
    assert not cut and any(x.startswith("-") for x in lines) and any(x.startswith("+") for x in lines)


def test_routes_follow_the_rights(store):
    first, second = RAW["profiles"]
    raw = {**RAW, "profiles": [{**first, "admin": True, "ha_access": "write"}, {**second, "house_access": "view", "ha_access": "read"}]}
    ha = Ha()
    client = TestClient(build_ingress_app(parse_settings(raw, frozenset({"testclient"})), store, FakeBackend(), ha=ha))
    store.sync_profiles(["adm01", "dora"])
    journal = Journal(store, ha)
    ha.configs[("automation", "a1")] = {"alias": "Neu"}
    run(journal.record("adm01", "Admin", "chat1", kind="automation", ident="a1", name="Neu", before={"alias": "Alt"}))
    admin, viewer = as_user(ADM01, write=True), as_user(DORA, write=True)

    listed = client.get("/api/house/changes", headers=viewer).json()
    assert listed["changes"][0]["chat_id"] == "" and not listed["can_compare"]
    entry = listed["changes"][0]["id"]
    assert client.get(f"/api/house/changes/{entry}", headers=viewer).status_code == 403
    assert client.post(f"/api/house/changes/{entry}/undo", json={}, headers=viewer).status_code == 403

    listed = client.get("/api/house/changes", headers=admin).json()
    assert listed["changes"][0]["chat_id"] == "chat1" and listed["can_undo"]
    assert client.get(f"/api/house/changes/{entry}", headers=admin).json()["lines"]
    assert client.get("/api/house/changes/999", headers=admin).status_code == 404
    ha.configs[("automation", "a1")] = {"alias": "Von Hand"}
    assert client.post(f"/api/house/changes/{entry}/undo", json={}, headers=admin).json() == {"changed_since": True}
    ha.broken = True
    assert client.post(f"/api/house/changes/{entry}/undo", json={"force": True}, headers=admin).status_code == 502
    ha.broken = False
    after = client.post(f"/api/house/changes/{entry}/undo", json={"force": True}, headers=admin).json()
    assert ha.configs[("automation", "a1")]["alias"] == "Alt" and after["changes"][0]["action"] == "undo"
