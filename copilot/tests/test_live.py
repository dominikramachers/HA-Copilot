"""Live-Gespräch (GPT-Live): nur wenn eingeschaltet, der Schlüssel bleibt im Add-on, der Browser darf nichts umstellen."""
import json

import httpx
import pytest

from app import live
from conftest import ADM01, RAW, parse_with_fixed
from test_voice import HEAD, app_client, post

SDP = "v=0\r\no=- 1 2 IN IP4 127.0.0.1\r\n"
ON = {"voice_access_default": "on", "openai_api_key": "sk-geheim", "voice_live": True}


def openai(requests, status=201):
    def handle(request):
        requests.append(request)
        if status != 201:
            return httpx.Response(status, json={"error": {"message": "nein sk-geheim"}})
        return httpx.Response(201, json={"session": {"id": "live_1"}, "transport": {"type": "webrtc", "sdp": "v=0 antwort"}})
    return httpx.MockTransport(handle)


def test_live_is_off_unless_switched_on_and_a_key_exists(store):
    for options in ({"voice_access_default": "on", "openai_api_key": "sk"}, {"voice_access_default": "on", "voice_live": True}):
        client = app_client(store, **options)
        assert client.get("/api/voice", headers=HEAD).json()["live"] is False
        assert post(client, "/api/voice/live", json={"sdp": SDP}).status_code == 403
    assert app_client(store, **ON).get("/api/voice", headers=HEAD).json()["live"] is True


def test_live_needs_the_voice_right(store):
    requests = []
    client = app_client(store, transport=openai(requests), openai_api_key="sk", voice_live=True)
    assert client.get("/api/voice", headers=HEAD).json()["live"] is False
    assert post(client, "/api/voice/live", json={"sdp": SDP}).status_code == 403
    assert not requests


def test_a_session_is_created_with_the_key_on_the_server_and_a_locked_browser_channel(store):
    requests = []
    client = app_client(store, transport=openai(requests), voice_instructions="Nenne Räume beim Namen.", **ON)
    response = post(client, "/api/voice/live", json={"sdp": SDP})
    assert response.status_code == 200
    assert response.json() == {"sdp": "v=0 antwort", "idle": live.CLOSE_SECONDS, "max": live.MAX_SECONDS}
    assert "sk-geheim" not in response.text
    request = requests[0]
    assert str(request.url) == "https://api.openai.com/v1/live/sessions"
    assert request.headers["authorization"] == "Bearer sk-geheim"
    body = json.loads(request.content)
    assert body["transport"] == {"type": "webrtc", "sdp": SDP}
    session = body["session"]
    assert session["model"] == live.MODEL and session["store"] is False
    assert session["delegation"]["type"] == "client"
    assert session["audio"]["output"]["voice"] == "nuri"  # weiblich ist der Standard
    assert session["wake_policy"] == {"type": "speech"} and 5 <= session["idle_timeout_s"] <= 60
    assert "Nenne Räume beim Namen." in session["instructions"]
    allowed = session["client"]["data_channel"]["allowed_client_events"]
    assert "session.commentary.append" in allowed and "session.close" in allowed
    # der Browser darf weder die Anweisungen ändern noch die Sitzung umstellen
    assert not {"session.instructions.append", "session.update", "session.start"} & set(allowed)


def test_the_chosen_voice_gender_applies(store):
    requests = []
    client = app_client(store, transport=openai(requests), **ON)
    assert client.put("/api/me/voice", json={"gender": "male"}, headers={"X-Requested-With": "ki-chat", "X-Remote-User-Id": ADM01}).status_code == 200
    post(client, "/api/voice/live", json={"sdp": SDP})
    session = json.loads(requests[0].content)["session"]
    assert session["audio"]["output"]["voice"] == "flitz"
    assert "der Sprachassistent" in session["instructions"]


def test_voice_names_per_language():
    assert live.voice_name("de", "female") == "nuri" and live.voice_name("de", "male") == "flitz"
    assert live.voice_name("en", "female") == "marin" and live.voice_name("en", "male") == "meridian"


@pytest.mark.parametrize("status", [401, 429, 500])
def test_errors_are_readable_and_never_leak_the_key(store, status):
    client = app_client(store, transport=openai([], status), **ON)
    response = post(client, "/api/voice/live", json={"sdp": SDP})
    assert response.status_code == 422 and "sk-geheim" not in response.text and "nein" not in response.text


def test_live_option_is_read_from_the_voice_group():
    assert parse_with_fixed({**RAW, "voice": {"live": True}}, frozenset({"testclient"})).voice_live is True
    assert parse_with_fixed(RAW, frozenset({"testclient"})).voice_live is False
