"""Modus „Auto“: Modell je nach Anspruch der Nachricht, nie ein teures Modell, Ausweichen bei erreichtem Limit."""

from app import autoroute as ar
from app.autoroute import LIGHT, NORMAL, STRONG

TIERS = ar.Tiers.from_choices("claude-sonnet-5-5", ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5", "gpt-5.6-sol"])


def test_tiers_from_choices_and_fallback():
    assert TIERS == ar.Tiers("claude-haiku-5-5", "claude-sonnet-5-5")
    only = ar.Tiers.from_choices("claude-sonnet-5-5", ["claude-sonnet-5-5", "gpt-5.6-terra"])
    assert only.model(LIGHT) == only.model(STRONG) == "claude-sonnet-5-5"  # fehlt ein Modell, gilt das normale; nie OpenAI


def test_auto_never_picks_an_expensive_model():
    # Opus steht zur Wahl, wird aber auf keiner Stufe genommen, auch nicht für anspruchsvolle Anfragen
    assert {TIERS.model(level) for level in (LIGHT, NORMAL, STRONG)} == {"claude-haiku-5-5", "claude-sonnet-5-5"}
    hard = ar.route("Analysiere bitte die Firewall-Regeln und schlage eine bessere Struktur der Zonen vor", TIERS, effort="high")
    assert hard.level == STRONG and hard.model == "claude-sonnet-5-5"
    assert ar.route("x", TIERS, research=True).model == "claude-sonnet-5-5"
    # Ist Opus als Standardmodell der App eingestellt, nimmt Auto trotzdem Sonnet (sonst Haiku)
    assert ar.Tiers.from_choices("claude-opus-5-5", ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]).normal == "claude-sonnet-5-5"
    assert ar.Tiers.from_choices("claude-opus-5-5", ["claude-opus-5-5", "claude-haiku-5-5"]).normal == "claude-haiku-5-5"
    # bei OpenAI nie das letzte (größte) Modell der Liste
    gpt = ar.openai_tiers(["gpt-5.6-terra", "gpt-5.6-luna", "gpt-5.6-sol"])
    assert gpt == ar.Tiers("gpt-5.6-terra", "gpt-5.6-luna")
    assert {gpt.model(level) for level in (LIGHT, NORMAL, STRONG)} == {"gpt-5.6-terra", "gpt-5.6-luna"}
    assert ar.family_of("claude-opus-5-5") == "opus" and ar.family_of("gpt-5.6-sol") == "" and ar.is_expensive("claude-fable-5-2")


def test_light_requests():
    for text in ("Hallo", "Danke!", "Schalte das Licht im Wohnzimmer an", "Wie warm ist es im Bad?", "Mach die Vitrine aus", "Wie spät ist es?"):
        assert ar.level_for(text) == LIGHT, text


def test_normal_requests():
    assert ar.level_for("Erstelle eine Automation, die abends um 22 Uhr alle Lichter im Erdgeschoss ausschaltet") == NORMAL
    assert ar.level_for("Was ist der Unterschied zwischen Zigbee und Thread, und was passt besser zu meinem Haushalt?") == NORMAL
    assert ar.level_for("Hallo", attachments=[{"name": "foto.jpg", "mime": "image/jpeg"}]) == NORMAL  # Anhang: nie leicht
    assert ar.level_for("Schreibe ein kurzes Python-Skript") == NORMAL


def test_strong_requests():
    assert ar.level_for("x", research=True) == STRONG
    assert ar.level_for("Hallo", effort="high") == STRONG
    assert ar.level_for("Analysiere bitte die Firewall-Regeln und schlage eine bessere Struktur der Zonen vor") == STRONG
    assert ar.level_for("Bitte prüfen: " + "a " * 800) == STRONG  # lange Nachricht
    code = "```python\n" + "\n".join(f"x{i} = {i}" for i in range(45)) + "\n```\nWarum ist das langsam?"
    assert ar.level_for(code) == STRONG
    docs = [{"name": "a.pdf", "mime": "application/pdf"}, {"name": "b.xlsx", "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}]
    assert ar.level_for("Vergleiche", attachments=docs) == STRONG
    assert ar.level_for("Review", attachments=[]) == NORMAL  # ein einzelnes Wort ist noch keine schwere Aufgabe, aber auch nicht leicht


def test_low_effort_allows_light_for_short_questions():
    assert ar.level_for("Wer war der erste Bundeskanzler der Bundesrepublik?", effort="low") == LIGHT


def test_follow_ups_keep_the_level_of_the_chat():
    assert ar.level_for("Ja, mach das so", in_chat=True, previous=STRONG) == STRONG
    assert ar.level_for("Ja, mach das so", in_chat=True, previous=None) == LIGHT
    assert ar.level_for("Ja", in_chat=True, previous=NORMAL) == NORMAL
    # Lange neue Aufgaben im selben Chat werden neu bewertet
    assert ar.level_for("Schreibe " + "eine längere Beschreibung " * 15, in_chat=True, previous=STRONG) == NORMAL
    # Mit Anhang wird ebenfalls neu bewertet
    assert ar.level_for("Und das hier?", attachments=[{"name": "x.png", "mime": "image/png"}], in_chat=True, previous=STRONG) == NORMAL


def test_memory_is_bounded():
    mem = ar.AutoMemory(limit=2)
    mem.set(("a", "1"), LIGHT)
    mem.set(("a", "2"), NORMAL)
    mem.set(("a", "3"), STRONG)
    assert mem.get(("a", "1")) is None and mem.get(("a", "3")) == (STRONG, "claude")
    mem.forget(("a", "3"))
    assert mem.get(("a", "3")) is None


def test_pasted_text_counts_as_message_and_kinds_count_as_documents():
    pasted = {"name": "Eingefügt", "kind": "text", "pasted": True, "text": "Zeile\n" * 400}
    assert ar.level_for("Schau mal", attachments=[pasted]) == STRONG
    assert ar.level_for("Was steht drin?", attachments=[{"name": "x", "kind": "pdf"}, {"name": "y", "kind": "word"}]) == STRONG


GPT = ar.openai_tiers(["gpt-5.6-terra", "gpt-5.6-luna", "gpt-5.6-sol"])


def _choice(model, level=NORMAL, provider="claude"):
    return ar.Choice(model, level, provider)


def test_blocked_reads_only_reached_limits():
    rejected = lambda kind: {"type": kind, "status": "rejected"}  # noqa: E731
    warning = {"type": "five_hour", "status": "allowed_warning"}
    assert ar.Blocked.from_limits([]) == ar.Blocked()
    assert ar.Blocked.from_limits([warning]) == ar.Blocked()  # Warnung ist noch kein erreichtes Limit
    assert ar.Blocked.from_limits([rejected("seven_day_sonnet")]).families == {"sonnet"}
    assert not ar.Blocked.from_limits([rejected("seven_day_sonnet")]).claude
    for kind in ("five_hour", "seven_day", "overage"):
        assert ar.Blocked.from_limits([rejected(kind)]).claude
    assert ar.Blocked.from_limits([], openai=True).openai


def test_sonnet_limit_falls_back_to_the_cheaper_haiku():
    blocked = ar.Blocked(families=frozenset({"sonnet"}))
    out = ar.apply_limits(_choice("claude-sonnet-5-5"), TIERS, GPT, blocked)
    assert (out.model, out.provider, out.wanted, out.limit) == ("claude-haiku-5-5", "claude", "claude-sonnet-5-5", "family")
    # Haiku ist vom Limit für Sonnet nicht betroffen, Opus wird nie als Ausweg genommen
    assert ar.apply_limits(_choice("claude-haiku-5-5", LIGHT), TIERS, GPT, blocked).limit == ""
    assert ar.apply_limits(_choice("claude-sonnet-5-5"), TIERS, GPT, ar.Blocked(families=frozenset({"opus"}))).limit == ""


def test_family_limit_without_a_cheaper_model_goes_to_chatgpt_or_stays():
    only_sonnet = ar.Tiers.from_choices("claude-sonnet-5-5", ["claude-sonnet-5-5"])
    blocked = ar.Blocked(families=frozenset({"sonnet"}))
    out = ar.apply_limits(_choice("claude-sonnet-5-5"), only_sonnet, GPT, blocked)
    assert (out.model, out.provider, out.limit) == ("gpt-5.6-luna", "openai", "claude")
    assert ar.apply_limits(_choice("claude-sonnet-5-5"), only_sonnet, None, blocked).limit == ""  # nichts Besseres: Wahl bleibt


def test_claude_limit_moves_to_chatgpt_but_never_when_that_is_spent_too():
    blocked = ar.Blocked(claude=True)
    out = ar.apply_limits(_choice("claude-haiku-5-5", LIGHT), TIERS, GPT, blocked)
    assert (out.model, out.provider, out.wanted, out.limit) == ("gpt-5.6-terra", "openai", "claude-haiku-5-5", "claude")
    assert ar.apply_limits(_choice("claude-sonnet-5-5", STRONG), TIERS, GPT, blocked).model == "gpt-5.6-luna"  # nie das größte Modell
    assert ar.apply_limits(_choice("claude-sonnet-5-5"), TIERS, None, blocked).limit == ""  # ChatGPT aus: der Fehler erscheint wie sonst
    both = ar.Blocked(claude=True, openai=True)
    assert ar.apply_limits(_choice("claude-sonnet-5-5"), TIERS, GPT, both).limit == ""


def test_chatgpt_monthly_limit_falls_back_to_claude_at_the_same_level():
    blocked = ar.Blocked(openai=True)
    out = ar.apply_limits(_choice("gpt-5.6-luna", NORMAL, "openai"), TIERS, GPT, blocked)
    assert (out.model, out.provider, out.wanted, out.limit) == ("claude-sonnet-5-5", "claude", "gpt-5.6-luna", "openai")
    assert ar.apply_limits(_choice("gpt-5.6-terra", LIGHT, "openai"), TIERS, GPT, blocked).model == "claude-haiku-5-5"
    assert ar.apply_limits(_choice("claude-sonnet-5-5"), TIERS, GPT, blocked).limit == ""  # Claude-Wahl bleibt unberührt


def test_limit_notice_is_shown_once_per_case():
    mem = ar.AutoMemory(limit=2)
    key = ("a", "1")
    fell = ar.Choice("claude-haiku-5-5", LIGHT, "claude", wanted="claude-sonnet-5-5", limit="family")
    assert mem.limit_noted(key, fell) is False
    mem.note_limit(key, fell)
    assert mem.limit_noted(key, fell) is True  # gleicher Fall: kein zweiter Hinweis
    assert mem.limit_noted(key, ar.Choice("gpt-5.6-terra", LIGHT, "openai", wanted="claude-haiku-5-5", limit="claude")) is False  # anderer Fall
    assert mem.limit_noted(key, ar.Choice("claude-sonnet-5-5", NORMAL, "claude")) is True  # Limit vorbei: Merkung weg
    assert mem.limit_noted(key, fell) is False  # und beim nächsten Limit wieder ein Hinweis
    mem.note_limit(("a", "2"), fell); mem.note_limit(("a", "3"), fell); mem.note_limit(("a", "4"), fell)
    assert mem.limit_noted(("a", "2"), fell) is False  # begrenzt wie die Stufenmerkung
