"""ha_resources, ha_backups und der Filter von ha_ws (0.69.5): große Antworten nie stillschweigend abschneiden."""
import json
import urllib.parse

import pytest

from app.ha_client import HaApiError
from app.ha_tools import ToolError, decode_resource_url, encode_resource_url
from test_ha_tools import Asker, FakeHa, box, run, tool

CARD = "class A extends HTMLElement{}\ncustomElements.define('doralab-tile-v8',A);\n" + "// füllung\n" * 2000


class ResHa(FakeHa):
    def __init__(self):
        super().__init__()
        self.resources = [
            {"id": "r1", "type": "module", "url": encode_resource_url("text/javascript", CARD)},
            {"id": "r2", "type": "module", "url": "data:text/javascript;charset=utf-8," + urllib.parse.quote("customElements.define('alt-karte',class extends HTMLElement{});")},
            {"id": "r3", "type": "module", "url": "/local/community/mushroom/mushroom.js?v=1"},
        ]
        self.dash = {"views": [{"cards": [{"type": "custom:doralab-tile-v8"}]}]}

    async def call(self, command):
        kind = command["type"]
        self.calls.append(command)
        if kind == "lovelace/resources":
            return [dict(r) for r in self.resources]
        if kind == "lovelace/resources/update":
            for r in self.resources:
                if r["id"] == command["resource_id"]:
                    r.update(type=command["res_type"], url=command["url"])
            return None
        if kind == "lovelace/resources/delete":
            self.resources = [r for r in self.resources if r["id"] != command["resource_id"]]
            return None
        if kind == "lovelace/dashboards/list":
            return [{"url_path": "mein-zuhause"}]
        if kind == "lovelace/config":
            return self.dash if command.get("url_path") == "mein-zuhause" else {"views": []}
        return await super().call(command)


def test_decode_both_encodings():
    assert decode_resource_url(encode_resource_url("text/css", "a { b: c }")) == ("text/css", "a { b: c }")
    assert decode_resource_url("data:text/javascript;charset=utf-8," + urllib.parse.quote("ü 1"))[1] == "ü 1"
    assert decode_resource_url("/local/x.js") is None


def test_list_has_no_code_and_search_finds_text():
    ha = ResHa()
    tb = box(ha, "write")
    out = run(tool(tb, "ha_resources")({"action": "list"}))
    assert "doralab-tile-v8" in out and "alt-karte" in out and len(out) < 3000  # nur Namen und Anfang, nie der ganze Code
    found = run(tool(tb, "ha_resources")({"action": "search", "query": "füllung"}))
    assert '"r1"' in found and '"treffer":2000' in found and "alt-karte" not in found
    only = run(tool(tb, "ha_resources")({"action": "list", "query": "alt-karte"}))
    assert '"gesamt":1' in only


def test_read_in_slices_to_the_end():
    ha = ResHa()
    read = tool(box(ha, "write"), "ha_resources")
    first = run(read({"action": "read", "id": "r1", "length": 100}))
    assert "weiterlesen mit offset=" in first and "class A" in first
    total = len(CARD)
    last = run(read({"action": "read", "id": "r1", "offset": total - 20, "length": 100}))
    assert "Ende)" in last and f"von {total}" in last
    with pytest.raises(ToolError, match="gibt es nicht"):
        run(read({"action": "read", "id": "nope"}))


def test_update_by_edits_backs_up_and_verifies(tmp_path):
    ha = ResHa()
    asker = Asker("allow")
    tb = box(ha, "write", asker=asker, tmp=tmp_path)
    update = tool(tb, "ha_resources")
    out = run(update({"action": "update", "id": "r1", "edits": [{"old": "class A extends", "new": "class B extends"}, {"old": "define('doralab-tile-v8',A)", "new": "define('doralab-tile-v8',B)"}]}))
    assert "Gespeichert" in out and "stimmt mit dem Gewollten überein" in out and "Neuladen" in out
    assert "class B extends" in decode_resource_url(ha.resources[0]["url"])[1]
    saved = list(tmp_path.glob("*resource-r1.json"))
    assert len(saved) == 1 and "class A extends" in json.loads(saved[0].read_text())["content"]
    assert asker.asked and asker.asked[0][0].startswith("Ressource r1")


def test_update_edit_must_match_exactly_once(tmp_path):
    ha = ResHa()
    tb = box(ha, "write", asker=Asker("allow"), tmp=tmp_path)
    update = tool(tb, "ha_resources")
    before = ha.resources[0]["url"]
    with pytest.raises(ToolError, match="2000-mal"):
        run(update({"action": "update", "id": "r1", "edits": [{"old": "// füllung", "new": "x"}]}))
    with pytest.raises(ToolError, match="0-mal"):
        run(update({"action": "update", "id": "r1", "edits": [{"old": "gibt es nicht", "new": "x"}]}))
    with pytest.raises(ToolError, match="Genau eines"):
        run(update({"action": "update", "id": "r1"}))
    assert ha.resources[0]["url"] == before and not list(tmp_path.glob("*.json"))


def test_update_denied_changes_nothing(tmp_path):
    ha = ResHa()
    tb = box(ha, "write", asker=Asker("deny"), tmp=tmp_path)
    out = run(tool(tb, "ha_resources")({"action": "update", "id": "r2", "content": "customElements.define('neu',class extends HTMLElement{});"}))
    assert "abgelehnt" in out and "alt-karte" in decode_resource_url(ha.resources[1]["url"])[1]


def test_delete_refuses_used_resource_unless_forced(tmp_path):
    ha = ResHa()
    tb = box(ha, "write", asker=Asker("allow"), tmp=tmp_path)
    delete = tool(tb, "ha_resources")
    with pytest.raises(ToolError, match="noch verwendet.*mein-zuhause"):
        run(delete({"action": "delete", "id": "r1"}))
    assert len(ha.resources) == 3
    assert "Gelöscht" in run(delete({"action": "delete", "id": "r2"}))  # keine Karte nutzt sie
    assert [r["id"] for r in ha.resources] == ["r1", "r3"] and list(tmp_path.glob("*resource-r2.json"))
    assert "Gelöscht" in run(delete({"action": "delete", "id": "r1", "force": True}))


def test_ws_never_dumps_data_urls_and_filters_and_pages():
    ha = ResHa()
    ws = tool(box(ha, "write"), "ha_ws")
    out = run(ws({"type": "lovelace/resources"}))
    assert "data-Adresse" in out and "füllung" not in out and "mushroom.js" in out
    small = run(ws({"type": "lovelace/resources", "select": ["id"], "contains": "mushroom"}))
    assert small.endswith('[{"id":"r3"}]')
    page1 = run(ws({"type": "lovelace/resources", "length": 40}))
    assert "weiterlesen mit offset=" in page1
    off = int(page1.rsplit("offset=", 1)[1].rstrip(")"))
    assert run(ws({"type": "lovelace/resources", "offset": off, "length": 5000})).count("Ende)") == 1


def test_backups_list_and_read(tmp_path):
    ha = ResHa()
    tb = box(ha, "write", asker=Asker("allow"), tmp=tmp_path)
    run(tool(tb, "ha_save_dashboard")({"url_path": "mein-zuhause", "config": {"views": [{"title": "Neu"}]}}))
    run(tool(tb, "ha_resources")({"action": "update", "id": "r2", "content": "customElements.define('x',class extends HTMLElement{});"}))
    backups = tool(tb, "ha_backups")
    listing = run(backups({"action": "list"}))
    assert "dashboard-mein-zuhause" in listing and "resource-r2" in listing
    only = run(backups({"action": "list", "query": "dashboard"}))
    assert "resource-r2" not in only
    name = next(f.name for f in tmp_path.glob("*dashboard-mein-zuhause.json"))
    assert "doralab-tile-v8" in run(backups({"action": "read", "name": name}))
    for bad in ("../x.json", "nope.json", "a/b.json"):
        with pytest.raises(ToolError):
            run(backups({"action": "read", "name": bad}))


def test_new_tools_need_write_level():
    ha = ResHa()
    for level in ("read", "execute"):
        names = {s.name for s in box(ha, level).specs()}
        assert not {"ha_resources", "ha_backups"} & names
    with pytest.raises(ToolError, match="Berechtigung"):
        run(box(ha, "execute").resources({"action": "list"}))
