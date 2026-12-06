"""Tabellen im Chat: ganze Wörter, waagerecht scrollbar, schmal ab drei Spalten als Karten (Regeln als Quelltext geprüft)."""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
JS = (STATIC / "markdown.js").read_text(encoding="utf-8")


def rule(selector: str) -> str:
    match = re.search(r"^" + re.escape(selector) + r"\s*\{([^}]*)\}", CSS, re.M)
    assert match, f"Regel fehlt: {selector}"
    return match.group(1)


def test_cells_break_between_words_and_headers_may_wrap():
    cells = rule(".md th, .md td")
    assert "overflow-wrap: break-word" in cells and "word-break: normal" in cells
    assert "anywhere" not in cells  # .msg erlaubt „anywhere“ und würde die Spalten auf ein Zeichen quetschen
    assert "nowrap" not in rule(".md th")


def test_wide_tables_scroll_inside_their_frame():
    frame = rule(".md .tbl")
    assert "overflow-x: auto" in frame and "container: md-tbl / inline-size" in frame


def test_narrow_multi_column_tables_become_cards():
    block = CSS[CSS.index("@container md-tbl"):]
    block = block[:block.index("\n}\n") + 3]
    assert "(max-width: 560px)" in block
    assert ".md .tbl-multi tr" in block and "display: block" in block
    assert "attr(data-label)" in block
    assert "clip-path: inset(50%)" in block  # Kopfzeile bleibt für Screenreader


def test_renderer_marks_columns_labels_and_roles():
    for needle in ('"tbl-multi"', "labels.length >= 3", '"data-label"', 'setAttribute("role", "table")', '"columnheader"', '"cell"', '"row"', '"rowgroup"'):
        assert needle in JS, needle
