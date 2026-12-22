"""Browser im Add-on: Argumente, fehlender Browser und (wenn ein Chrome da ist) eine echte Aufnahme ohne Netzwerk."""
import asyncio
import shutil

import pytest

from app import browser


def run(coro):
    return asyncio.run(coro)


def test_arguments_are_checked_before_anything_starts():
    with pytest.raises(browser.BrowserError, match="leer"):
        browser._check_args("  ", "desktop", None, None, False)
    with pytest.raises(browser.BrowserError, match="zu groß"):
        browser._check_args("x" * (browser.MAX_HTML_BYTES + 1), "desktop", None, None, False)
    with pytest.raises(browser.BrowserError, match="device"):
        browser._check_args("<p>x</p>", "tv", None, None, False)
    with pytest.raises(browser.BrowserError, match="width"):
        browser._check_args("<p>x</p>", "desktop", 50, None, False)
    assert browser._check_args("<p>x</p>", "phone", None, None, False) == (390, 844, True)
    assert browser._check_args("<p>x</p>", "desktop", 900, 500, False) == (900, 500, False)


def test_without_a_browser_the_message_is_honest(monkeypatch):
    monkeypatch.setattr(browser, "chrome_path", lambda: None)
    assert browser.available() is False
    with pytest.raises(browser.BrowserError, match="kein Browser"):
        run(browser.screenshot("<p>x</p>"))


@pytest.mark.parametrize("failures", [1, 2])
def test_slow_start_is_retried_once(monkeypatch, failures):
    calls = []

    async def debug_url(profile, proc):
        calls.append(profile)
        if len(calls) <= failures:
            raise browser.BrowserError("Der Browser hat sich nicht rechtzeitig gemeldet.")
        raise RuntimeError("gestartet")  # weiter muss der Test nicht laufen

    class Proc:
        returncode = 0

    async def spawn(*args, **kwargs):
        return Proc()

    monkeypatch.setattr(browser, "chrome_path", lambda: "chromium")
    monkeypatch.setattr(browser, "_debug_url", debug_url)
    monkeypatch.setattr(browser.asyncio, "create_subprocess_exec", spawn)
    with pytest.raises(RuntimeError if failures == 1 else browser.BrowserError):
        run(browser.screenshot("<p>x</p>"))
    assert len(calls) == 2 and calls[0] != calls[1]


needs_chrome = pytest.mark.skipif(not browser.available(), reason="kein Chromium/Chrome installiert")


@needs_chrome
def test_real_capture_reports_page_errors_and_blocks_the_network():
    html = ('<!doctype html><body style="margin:0;background:#c00"><h1>Hallo</h1><img src="http://127.0.0.1:9/x.png">'
            '<img src="https://example.com/y.png"><script>nope()</script></body>')
    data, info = run(browser.screenshot(html, device="phone"))
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert (info["width"], info["height"]) == (390, 844)
    text = " ".join(info["problems"])
    assert "Skriptfehler" in text and any(p.endswith("https://example.com/y.png") for p in info["problems"])
    assert info["blocked_requests"] >= 2


@needs_chrome
def test_real_capture_of_a_tall_page_and_a_hanging_script(monkeypatch):
    data, info = run(browser.screenshot('<body style="margin:0"><div style="height:2000px;background:#036"></div>', full_page=True))
    assert info["page_height"] == 2000 and info["height"] == 2000 and not info["cut"]
    monkeypatch.setattr(browser, "TOTAL_TIMEOUT", 6)
    with pytest.raises(browser.BrowserError, match="zu lange"):
        run(browser.screenshot("<script>while(true){}</script>"))
