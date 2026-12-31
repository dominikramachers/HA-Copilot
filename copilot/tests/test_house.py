"""Seite „Haus“: Befunde, Zugriffsstufen, Ignorieren, Zeitplan."""
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, parse_settings
from app.ha_client import HaApiError
from app.house import HouseCheck, build_findings
from app.main import build_ingress_app

from conftest import ADM01, DORA, RAW, FakeBackend, as_user

NOW = 2_000_000_000.0
OLD = datetime.fromtimestamp(NOW - 7200, timezone.utc).isoformat()
FRESH = datetime.fromtimestamp(NOW - 60, timezone.utc).isoformat()


def state(eid, value="on", changed=OLD, **attrs):
    return {"entity_id": eid, "state": value, "attributes": attrs, "last_changed": changed}


def reg(eid, device="", platform="demo"):
    return {"entity_id": eid, "device_id": device, "platform": platform}


DATA = {
    "states": [
        state("vacuum.robo", "unavailable"), state("sensor.robo_akku", "unavailable"), state("sensor.robo_karte", "unavailable"),
        state("switch.dose", "unavailable"), state("sensor.dose_leistung", "5"),  # nur eine von zweien: kein Befund
        state("lock.tuer", "unavailable"), state("sensor.tuer_ok", "1"),  # ein Schloss zählt auch allein
        state("switch.neu_a", "unavailable", changed=FRESH), state("switch.neu_b", "unavailable", changed=FRESH),
        state("sensor.weg", "unavailable", restored=True),
        state("sensor.handy_a", "unavailable"), state("sensor.handy_b", "unavailable"),
        state("sensor.akku_leer", "12", device_class="battery", friendly_name="Fenster Akku"),
        state("sensor.akku_voll", "90", device_class="battery"),
        state("automation.kaputt", "on", id="a1", friendly_name="Flurlicht"),
        state("automation.heil", "on", id="a2", friendly_name="Gut"),
        state("update.core", "on", title="Home Assistant Core", installed_version="1", latest_version="2"),
        state("update.os", "off"),
    ],
    "entities": [
        reg("vacuum.robo", "d1", "dreame"), reg("sensor.robo_akku", "d1", "dreame"), reg("sensor.robo_karte", "d1", "dreame"),
        reg("switch.dose", "d2"), reg("sensor.dose_leistung", "d2"), reg("lock.tuer", "d3"), reg("sensor.tuer_ok", "d3"),
        reg("switch.neu_a", "d4"), reg("switch.neu_b", "d4"), reg("sensor.weg", "", "jellyfin"),
        reg("sensor.handy_a", "d5", "mobile_app"), reg("sensor.handy_b", "d5", "mobile_app"),
    ],
    "devices": [{"id": "d1", "name": "Saugroboter", "area_id": "eg"}, {"id": "d3", "name": "Haustür"}],
    "areas": [{"area_id": "eg", "name": "Erdgeschoss"}],
    "traces": [
        {"item_id": "a1", "script_execution": "finished", "timestamp": {"start": "2033-05-18T01:00:00+00:00"}},
        {"item_id": "a1", "script_execution": "error", "error": "Dienst fehlt", "timestamp": {"start": "2033-05-18T02:00:00+00:00"}},
        {"item_id": "a2", "script_execution": "error", "timestamp": {"start": "2033-05-18T01:00:00+00:00"}},
        {"item_id": "a2", "script_execution": "finished", "timestamp": {"start": "2033-05-18T02:00:00+00:00"}},
    ],
    "issues": [
        {"issue_id": "x", "domain": "demo", "severity": "warning", "translation_key": "alt", "translation_placeholders": {"name": "Dings"}},
        {"issue_id": "y", "domain": "demo", "severity": "error", "ignored": True},
    ],
    "issue_titles": {"component.demo.issues.alt.title": "{name} ist veraltet"},
}


def test_findings_group_by_device_and_rank_by_severity():
    findings, ok = build_findings(DATA, NOW)
    by_id = {f["id"]: f for f in findings}
    assert set(by_id) == {
        "device:d1", "device:d3", "orphan:jellyfin", "battery:sensor.akku_leer", "automation:a1", "repair:demo:x", "update:update.core:2",
    }
    assert by_id["device:d1"]["count"] == 3 and by_id["device:d1"]["severity"] == "check"
    assert by_id["device:d1"]["name"] == "Saugroboter" and by_id["device:d1"]["area"] == "Erdgeschoss"
    assert by_id["device:d3"]["severity"] == "urgent"
    assert by_id["automation:a1"]["severity"] == "urgent" and by_id["automation:a1"]["error"] == "Dienst fehlt"
    assert by_id["repair:demo:x"]["name"] == "Dings ist veraltet" and by_id["repair:demo:x"]["severity"] == "hint"
    assert [f["severity"] for f in findings] == sorted((f["severity"] for f in findings), key=["urgent", "check", "cleanup", "hint"].index)
    assert ok["battery_lowest"] == {"level": 12, "name": "Fenster Akku"} and not ok["batteries"] and not ok["updates"]


def test_healthy_house_has_no_findings():
    findings, ok = build_findings({"states": [state("light.a", "off")], "entities": []}, NOW)
    assert findings == [] and ok["batteries"] and ok["repairs"] and ok["updates"]


class FakeHa:
    enabled = True

    def __init__(self):
        self.fail = False
        self.commands = []

    async def call(self, command, timeout=None):
        self.commands.append(command["type"])
        if self.fail:
            raise HaApiError("weg")
        return {
            "get_states": [state("sensor.akku", "5", device_class="battery", friendly_name="Akku")],
            "config/entity_registry/list": [],
            "repairs/list_issues": {"issues": []},
        }.get(command["type"], [])

    async def admin_ids(self):
        return frozenset()


def make(store, ha=None, **raw):
    options = {**RAW, **raw}
    settings = parse_settings(options, frozenset({"testclient"}))
    store.sync_profiles(["adm01", "dora"])
    return TestClient(build_ingress_app(settings, store, FakeBackend(), ha=ha or FakeHa()))


def admin_profiles(**dora):
    first, second = RAW["profiles"]
    return [{**first, "admin": True}, {**second, **dora}]


def test_access_levels(store):
    client = make(store, profiles=admin_profiles())
    assert client.get("/api/me", headers=as_user(ADM01)).json()["house"] is True
    assert client.get("/api/me", headers=as_user(DORA)).json()["house"] is False
    assert client.get("/api/house", headers=as_user(DORA)).status_code == 403
    data = client.get("/api/house", headers=as_user(ADM01)).json()
    assert data["level"] == "manage" and [f["id"] for f in data["findings"]] == ["battery:sensor.akku"]


def test_view_may_check_but_not_ignore(store):
    client = make(store, profiles=admin_profiles(house_access="view"))
    headers = as_user(DORA, write=True)
    assert client.post("/api/house/check", headers=headers).status_code == 200
    assert client.post("/api/house/ignore", json={"id": "battery:sensor.akku"}, headers=headers).status_code == 403


def test_explicit_off_beats_admin(store):
    first, second = RAW["profiles"]
    client = make(store, profiles=[{**first, "admin": True, "house_access": "off"}, second])
    assert client.get("/api/house", headers=as_user(ADM01)).status_code == 403


def test_default_level_and_disabled(store):
    client = make(store, house={"access_default": "view"})
    assert client.get("/api/house", headers=as_user(DORA)).json()["level"] == "view"
    off = make(store, house={"enabled": False, "access_default": "manage"})
    assert off.get("/api/me", headers=as_user(DORA)).json()["house"] is False
    assert off.get("/api/house", headers=as_user(DORA)).status_code == 403


def test_ignore_and_show_again(store):
    client = make(store, profiles=admin_profiles())
    headers = as_user(ADM01, write=True)
    client.get("/api/house", headers=headers)
    data = client.post("/api/house/ignore", json={"id": "battery:sensor.akku", "days": 7}, headers=headers).json()
    assert data["findings"][0]["ignored"] and data["findings"][0]["ignored_until"] > time.time()
    assert client.get("/api/me", headers=headers).json()["house_open"] == 0
    data = client.post("/api/house/ignore", json={"id": "battery:sensor.akku", "ignore": False}, headers=headers).json()
    assert not data["findings"][0]["ignored"]
    assert client.post("/api/house/ignore", json={"id": "device:gibtsnicht"}, headers=headers).status_code == 404


def test_failed_check_keeps_the_last_result(store):
    ha = FakeHa()
    client = make(store, ha=ha, profiles=admin_profiles())
    headers = as_user(ADM01, write=True)
    client.post("/api/house/check", headers=headers)
    ha.fail = True
    assert client.post("/api/house/check", headers=headers).status_code == 502
    data = client.get("/api/house", headers=headers).json()
    assert data["failed"] and len(data["findings"]) == 1


def test_interval(store):
    check = HouseCheck(store, FakeHa())
    assert check.due(6)
    store.state_set("house_check", '{"checked_at": 1000}')
    assert not check.due(6, now=1000 + 5 * 3600)
    assert check.due(6, now=1000 + 6 * 3600)
    settings = parse_settings({**RAW, "house": {"check_hours": 1}})
    assert settings.house_check_hours == 1 and parse_settings(RAW).house_check_hours == 6


@pytest.mark.parametrize("raw", [{"house": {"check_hours": 0}}, {"house": {"access_default": "ja"}}])
def test_invalid_settings(raw):
    with pytest.raises(ConfigError):
        parse_settings({**RAW, **raw})
