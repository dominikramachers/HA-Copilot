"""Schritte je Antwort (``chat.max_turns``): Standard 60, 0 = unbegrenzt, eigene Meldung beim Erreichen der Grenze."""
import pytest

from app.backend import MAX_TOOL_TURNS, ClaudeSdkBackend, map_error, turn_limit_message
from app.config import MAX_TURNS_DEFAULT, ConfigError
from conftest import RAW, parse_with_fixed


def test_default_is_60_and_matches_the_backend_default():
    assert parse_with_fixed(RAW).max_turns == MAX_TURNS_DEFAULT == MAX_TOOL_TURNS == 60


def test_option_is_read_and_validated():
    assert parse_with_fixed({**RAW, "max_turns": 25}).max_turns == 25
    assert parse_with_fixed({**RAW, "max_turns": 0}).max_turns == 0  # unbegrenzt
    assert parse_with_fixed({**RAW, "max_turns": "40"}).max_turns == 40
    assert parse_with_fixed({**RAW, "max_turns": None}).max_turns == 60  # leer = Standard
    for bad in (-1, 1001, "viele", []):
        with pytest.raises(ConfigError):
            parse_with_fixed({**RAW, "max_turns": bad})


def test_claude_options_follow_the_limit(tmp_path):
    spec = [_noop_spec()]
    default = ClaudeSdkBackend("token", "claude-sonnet-5-5", tmp_path)
    assert default._options("low", tools=spec).max_turns == 60
    assert ClaudeSdkBackend("token", "claude-sonnet-5-5", tmp_path, max_turns=12)._options("low", tools=spec).max_turns == 12
    unlimited = ClaudeSdkBackend("token", "claude-sonnet-5-5", tmp_path, max_turns=0)
    assert unlimited._options("low", tools=spec).max_turns is None  # das Programm zählt dann nicht mit
    # Ohne Werkzeuge bleibt es bei einer Runde, auch bei „unbegrenzt“
    assert unlimited._options("low").max_turns == 1
    assert unlimited._options("low", web=True).max_turns is None


def test_turn_limit_message_explains_what_to_do():
    text = turn_limit_message(60)
    assert "60 Schritten" in text and "bleibt bestehen" in text and "„weiter“" in text and "Schritte je Antwort" in text and "0 = unbegrenzt" in text
    assert "Unbekannter Fehler" not in map_error(None, None, subtype="error_max_turns", turns=60)
    assert map_error(None, None, subtype="error_max_turns", turns=60) == text
    assert "60" not in turn_limit_message(None) and "Limit" in turn_limit_message(None)


def test_other_errors_are_unchanged():
    assert map_error(None, None) == "Unbekannter Fehler bei Claude."
    assert map_error(None, None, subtype="error_during_execution") == "Unbekannter Fehler bei Claude."
    assert "Nutzungslimit" in map_error(None, 429, subtype="success")


def _noop_spec():
    from app.ha_tools import ToolSpec

    async def handler(args):
        return "ok"

    return ToolSpec("ha_ping", "Test", {"type": "object", "properties": {}}, handler)
