import pytest

from app.config import DEFAULT_MODELS, ConfigError, parse_settings

RAW = {"users": {"profiles": [{"label": "Test"}]}}


def settings(**chat):
    return parse_settings({**RAW, "chat": chat}, frozenset())


def ids(s):
    return [m["id"] for m in s.model_choices()]


def test_default_list():
    s = settings()
    assert s.model == "claude-sonnet-5-6" and ids(s) == list(DEFAULT_MODELS)
    assert settings(claude_models="  ").models == DEFAULT_MODELS


def test_own_list_and_haiku_for_titles_and_voice():
    s = settings(model="claude-sonnet-5-6", claude_models="claude-fable-5-2, claude-haiku-9-1")
    assert ids(s) == ["claude-sonnet-5-6", "claude-fable-5-2", "claude-haiku-9-1"]
    assert s.title_model == s.voice_model == "claude-haiku-9-1"
    assert settings(claude_models="claude-opus-5-6").voice_model == "claude-haiku-5-5"


@pytest.mark.parametrize("value", ["gpt-5.6-terra", "claude-" + "x" * 70, ", ".join(f"claude-sonnet-{n}" for n in range(7))])
def test_invalid_list(value):
    with pytest.raises(ConfigError):
        settings(claude_models=value)


def test_superseded_models_move_unless_listed():
    s = settings(model="claude-sonnet-5-5")
    assert s.model == "claude-sonnet-5-6"
    assert s.model_replacements() == {"claude-sonnet-5-5": "claude-sonnet-5-6", "claude-opus-5-5": "claude-opus-5-6"}
    kept = settings(model="claude-sonnet-5-5", claude_models="claude-sonnet-5-5, claude-opus-5-6")
    assert kept.model == "claude-sonnet-5-5" and kept.model_replacements() == {"claude-opus-5-5": "claude-opus-5-6"}


def test_stored_choices_are_moved(store):
    store.set_profile_default_model("adm01", "claude-opus-5-5")
    chat = store.create_chat("adm01", "Test")["id"]
    store.set_chat_model("adm01", chat, "claude-sonnet-5-5")
    store.replace_models(settings().model_replacements())
    assert store.get_chat("adm01", chat)["model"] == "claude-sonnet-5-6"
