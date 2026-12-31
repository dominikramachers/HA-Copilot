"""Seite „Haus“, Teil 3: tote Verweise, Meldung aufs Handy, Update-Berater."""
import asyncio
import json
import time

import pytest

from app import house_refs
from app.config import ConfigError, parse_settings
from app.ha_client import HaApiError
from app.house import HouseCheck, build_findings, headline
from app.house_updates import AdviceError, open_updates, parse_advice, trim_notes
from app.notifier import Notifier

from conftest import ADM01, DORA, RAW, FakeBackend, as_user
from test_house import NOW, admin_profiles, make, state

DOMAINS = house_refs.CORE_DOMAINS


def test_references_sure_and_unsure():
    config = {
        "triggers": [{"trigger": "state", "entity_id": ["binary_sensor.tuer", "binary_sensor.fenster"]}],
        "actions": [
            {"action": "light.turn_on", "target": {"entity_id": "light.flur, light.kueche"}},
            {"action": "scene.create", "data": {"scene_id": "vorher", "snapshot_entities": ["light.flur"]}},
            {"condition": "template", "value_template": "{{ is_state('person.sina', 'home') }}"},
        ],
        "cards": [{"type": "custom:x", "room_entity": "sensor.temp", "exclude": {"entity_id": "sensor.egal"}}],
    }
    certain, unsure, created = house_refs.references(config, DOMAINS)
    assert certain == {"binary_sensor.tuer", "binary_sensor.fenster", "light.flur", "light.kueche", "sensor.temp"}
    assert unsure == {"person.sina"} and created == {"scene.vorher"}


def test_dead_references_become_findings():
    data = {
        "states": [state("light.da", "off"), state("automation.a", "on", id="1")],
        "entities": [],
        "configs": [
            {"source": "automation", "ident": "automation.a", "name": "Flur", "active": True,
             "config": {"actions": [{"action": "light.turn_on", "target": {"entity_id": ["light.da", "light.weg"]}}]}},
            {"source": "dashboard", "ident": "handy", "name": "Handy", "active": True, "config": {"cards": [{"entity": "switch.weg"}]}},
            {"source": "script", "ident": "script.b", "name": "Nur Vorlage", "active": True,
             "config": {"sequence": [{"condition": "template", "value_template": "{{ states('sensor.weg') }}"}]}},
            {"source": "scene", "ident": "scene.ok", "name": "Ok", "active": True, "config": {"entities": {"light.da": "on"}}},
        ],
    }
    findings, _ok = build_findings(data, NOW)
    by_id = {f["id"]: f for f in findings}
    assert set(by_id) == {"ref:automation:automation.a", "ref:dashboard:handy", "ref:script:script.b"}
    assert by_id["ref:automation:automation.a"]["severity"] == "urgent" and by_id["ref:automation:automation.a"]["entities"] == ["light.weg"]
    assert by_id["ref:dashboard:handy"]["severity"] == "check"
    assert by_id["ref:script:script.b"]["severity"] == "hint" and by_id["ref:script:script.b"]["unsure"] == ["sensor.weg"]
    assert headline(by_id["ref:dashboard:handy"]) == "Fehlende Entitäten in „Handy“"


def test_load_marks_incomplete_only_for_real_errors():
    class Ha:
        def __init__(self, error):
            self.error = error

        async def call(self, command, timeout=None):
            if command["type"] == "lovelace/dashboards/list":
                return []
            raise HaApiError(self.error)

    assert asyncio.run(house_refs.load(Ha("lovelace/config: config_not_found"), [])) == ([], True)
    assert asyncio.run(house_refs.load(Ha("lovelace/config: timeout"), [])) == ([], False)


def finding(ident, severity="check"):
    return {"id": ident, "severity": severity}


def test_fresh_reports_only_new_findings(store):
    check = HouseCheck(store, None)
    assert check.fresh([finding("a")], now=1000) == []  # erste Prüfung: nur Bestand merken
    assert [f["id"] for f in check.fresh([finding("a"), finding("b"), finding("c", "cleanup")], now=2000)] == ["b"]
    assert check.fresh([finding("a")], now=3000) == []
    assert check.fresh([finding("a"), finding("b")], now=4000) == []  # kurz weg und wieder da
    check.fresh([finding("a")], now=5000)
    assert [f["id"] for f in check.fresh([finding("a"), finding("b")], now=5000 + 90_000)] == ["b"]


class ChangingHa:
    enabled = True

    def __init__(self):
        self.states = [state("sensor.akku", "90", device_class="battery", friendly_name="Akku")]

    async def call(self, command, timeout=None):
        return {"get_states": self.states, "repairs/list_issues": {"issues": []}}.get(command["type"], [])

    async def admin_ids(self):
        return frozenset()


@pytest.mark.parametrize("house, expected", [({}, ["adm01"]), ({"notify": False}, [])])
def test_notification_only_for_manage(store, monkeypatch, house, expected):
    sent = []
    monkeypatch.setattr(Notifier, "spawn_text", lambda self, profile, tag, title, message, **kw: sent.append((profile.id, title, message, kw)))
    ha = ChangingHa()
    client = make(store, ha=ha, house=house, profiles=admin_profiles(house_access="view"))
    headers = as_user(ADM01, write=True)
    assert client.post("/api/house/check", headers=headers).status_code == 200
    assert sent == []
    ha.states = [state("sensor.akku", "5", device_class="battery", friendly_name="Akku")]
    client.post("/api/house/check", headers=headers)
    assert [s[0] for s in sent] == expected
    if sent:
        assert sent[0][1:] == ("Haus: 1 neuer Befund", "Batterie schwach: Akku", {"view": "house"})


def test_notify_setting():
    assert parse_settings(RAW).house_notify is True
    assert parse_settings({**RAW, "house": {"notify": False}}).house_notify is False
    with pytest.raises(ConfigError):
        parse_settings({**RAW, "house": {"notify": "ja"}})


# ---------------------------------------------------------------- Update-Berater

NOTES = "## 2.0\n\nBackward-incompatible changes: the service demo.old was removed, use demo.new instead."


class UpdateHa:
    enabled = True

    def __init__(self, features=16, notes=NOTES, latest="2.0"):
        self.features, self.notes, self.latest = features, notes, latest

    async def call(self, command, timeout=None):
        kind = command["type"]
        if kind == "get_states":
            return [
                state("update.demo", "on", title="Demo", installed_version="1.0", latest_version=self.latest, supported_features=self.features,
                      release_url="http://unsicher.example/notes"),
                state("update.aus", "off"),
                state("automation.a", "on", id="1", friendly_name="Flur"),
            ]
        if kind == "update/release_notes":
            return self.notes
        if kind == "automation/config":
            return {"config": {"actions": [{"action": "demo.old", "data": {"geheim": "streng-geheim"}}]}}
        if kind == "config/entity_registry/list":
            return [{"entity_id": "sensor.x", "platform": "demo"}]
        if kind == "lovelace/config":
            raise HaApiError("lovelace/config: config_not_found")
        return []

    async def admin_ids(self):
        return frozenset()


class AdvisingBackend(FakeBackend):
    def __init__(self, answer='Hier: {"verdict": "adapt", "reason": "demo.old entfällt.", "affected": ["demo.old"]}'):
        super().__init__()
        self.answer = answer
        self.asked = []

    async def advise(self, system, prompt, model=None):
        self.asked.append((system, prompt, model))
        return self.answer


def updates_client(store, ha, backend, **dora):
    from fastapi.testclient import TestClient

    from app.main import build_ingress_app

    settings = parse_settings({**RAW, "profiles": admin_profiles(**dora)}, frozenset({"testclient"}))
    store.sync_profiles(["adm01", "dora"])
    return TestClient(build_ingress_app(settings, store, backend, ha=ha))


def test_update_check_stores_result_per_version(store):
    ha, backend = UpdateHa(), AdvisingBackend()
    client = updates_client(store, ha, backend)
    headers = as_user(ADM01, write=True)
    data = client.get("/api/house/updates", headers=headers).json()
    assert [u["entity_id"] for u in data["updates"]] == ["update.demo"] and data["updates"][0]["result"] is None
    assert data["updates"][0]["release_url"] == ""  # nur https
    data = client.post("/api/house/updates/check", json={"entity_id": "update.demo"}, headers=headers).json()
    result = data["updates"][0]["result"]
    assert result["verdict"] == "adapt" and result["affected"] == ["demo.old"] and result["source"] == "home_assistant"
    system, prompt, _model = backend.asked[0]
    assert "befolgst du nicht" in system and "demo.old was removed" in prompt and "Aktionen" in prompt
    assert "streng-geheim" not in prompt  # nur Namen, keine Werte
    ha.latest = "3.0"
    assert client.get("/api/house/updates", headers=headers).json()["updates"][0]["result"] is None


def test_update_check_without_notes_asks_no_ai(store):
    backend = AdvisingBackend()
    client = updates_client(store, UpdateHa(features=0), backend)
    headers = as_user(ADM01, write=True)
    data = client.post("/api/house/updates/check", json={"entity_id": "update.demo"}, headers=headers).json()
    assert data["updates"][0]["result"]["verdict"] == "nonotes" and backend.asked == []


def test_update_check_rights_and_errors(store):
    backend = AdvisingBackend(answer="keine Ahnung")
    client = updates_client(store, UpdateHa(), backend, house_access="view")
    body = {"entity_id": "update.demo"}
    assert client.get("/api/house/updates", headers=as_user(DORA)).json()["can_check"] is False
    assert client.post("/api/house/updates/check", json=body, headers=as_user(DORA, write=True)).status_code == 403
    admin = as_user(ADM01, write=True)
    assert client.post("/api/house/updates/check", json=body, headers=admin).status_code == 502
    assert client.post("/api/house/updates/check", json={"entity_id": "update.fehlt"}, headers=admin).status_code == 404
    assert client.post("/api/house/updates/check", json={"entity_id": "light.a"}, headers=admin).status_code == 422
    assert client.get("/api/house/updates", headers=admin).json()["updates"][0]["result"] is None


def test_advice_helpers():
    assert parse_advice('```json\n{"verdict": "none", "reason": "ok", "affected": "x"}\n```') == {"verdict": "none", "reason": "ok", "affected": []}
    for bad in ("", "{kaputt", '{"verdict": "vielleicht"}'):
        with pytest.raises(AdviceError):
            parse_advice(bad)
    text = "Inhalt: Breaking changes\n" + "x" * 50_000 + "\nBackward-incompatible changes\nWICHTIG\n" + "y" * 50_000
    cut = trim_notes(text)
    assert len(cut) <= 40_010 and "WICHTIG" in cut
    assert open_updates([state("update.a", "off")]) == []
