"""Die HTML-Vorschau: eine feste, abgeschottete Seite; der Text aus der Antwort kommt nie durch den Server."""
from __future__ import annotations

from pathlib import Path

from app.previews import FRAME_HEADERS, PAGE
from tests.conftest import ADM01, as_user

APP_JS = (Path(__file__).parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")


def test_preview_frame_is_a_fixed_sealed_page(client):
    shown = client.get("/preview-frame", headers=as_user(ADM01))
    assert shown.status_code == 200 and shown.text == PAGE
    csp = shown.headers["content-security-policy"]
    assert csp == FRAME_HEADERS["Content-Security-Policy"]
    assert "sandbox allow-scripts" in csp and "default-src 'none'" in csp
    assert "connect-src" not in csp and "allow-same-origin" not in csp  # kein Netzwerk, keine Herkunft der App
    assert "'self'" not in csp.replace("frame-ancestors 'self'", "")
    assert shown.headers["cache-control"] == "no-store"


def test_preview_frame_guards_before_it_writes_and_listens_only_to_the_app():
    assert PAGE.index("RTCPeerConnection") < PAGE.index("document.write(")
    assert "event.source !== window.parent" in PAGE


def test_server_takes_no_html_and_returns_none(client):
    # früher: HTML hochladen und unter eigener Adresse als Seite zurückbekommen (CodeQL py/reflective-xss)
    assert client.post("/api/previews", json={"html": "<p>x</p>"}, headers=as_user(ADM01, True)).status_code in (404, 405)
    assert client.get("/preview/irgendwas", headers=as_user(ADM01)).status_code == 404
    assert client.get("/preview-frame?html=<script>x</script>", headers=as_user(ADM01)).text == PAGE


def test_app_hands_the_html_to_the_frame_by_message():
    assert 'frame.src = "preview-frame";' in APP_JS
    assert 'frame.setAttribute("sandbox", "allow-scripts");' in APP_JS and "allow-same-origin" not in APP_JS
    assert "api/previews" not in APP_JS
