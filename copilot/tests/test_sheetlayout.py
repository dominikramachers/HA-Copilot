"""Excel-Dateien: Tabellen erkennen und als echte Excel-Tabellen setzen, deutsche Formeln, Markdown in Zellen."""
import io
import json

import pytest

from app import mdblocks as md
from app import outbox, sheetlayout

openpyxl = pytest.importorskip("openpyxl")


def make(content, **kw):
    if not isinstance(content, str):
        content = json.dumps(content)
    return openpyxl.load_workbook(io.BytesIO(outbox.render("t.xlsx", content, "T", **kw)[0]))


def refs(ws):
    return sorted(t.ref for t in ws.tables.values())


def values(ws):
    return [[c.value for c in row] for row in ws.iter_rows()]


def test_title_rows_stay_above_the_table():
    ws = make({"rows": [["Budget 2027"], ["je Monat"], [], ["Posten", "Betrag"], ["Miete", 950], ["Strom", 80], ["Summe", "=SUM(B5:B6)"]]}).active
    assert refs(ws) == ["A4:B6"] and ws.freeze_panes == "A5" and ws.print_title_rows == "$4:$4"
    assert ws["A1"].font.b and ws["A1"].font.sz == 15 and ws["A4"].fill.fill_type == "solid"
    assert ws["A1"].fill.fill_type is None and ws["B7"].font.b and ws["B7"].border.top.style == "medium"
    assert ws.column_dimensions["A"].width < 20  # der lange Titel macht die erste Spalte nicht breit


def test_several_tables_on_one_sheet():
    ws = make({"rows": [["Ausgaben", "Betrag"], ["Miete", 950], [], ["Einnahmen", "Betrag"], ["Gehalt", 3000], [], ["Stand: Januar"]], "formats": {"Betrag": "euro"}}).active
    assert refs(ws) == ["A1:B2", "A4:B5"] and len({t.displayName for t in ws.tables.values()}) == 2
    assert ws["B2"].number_format == ws["B5"].number_format == outbox.EURO_FORMAT
    assert ws["A7"].font.i and ws["A7"].fill.fill_type is None


def test_own_total_row_is_not_doubled_and_stays_outside_the_table():
    ws = make({"rows": [["Posten", "Betrag"], ["a", 1], ["b", 2], ["Gesamt", "=SUM(B2:B3)"]], "totals": True}).active
    assert refs(ws) == ["A1:B3"] and ws.max_row == 4


def test_header_cells_become_unique_texts():
    ws = make({"rows": [["", 2026, 2027, "Wert", "Wert"], ["a", 1, 2, 3, 4]]}).active
    assert values(ws)[0] == ["Spalte1", "2026", "2027", "Wert", "Wert 2"]


def test_label_value_rows_without_header_get_no_table():
    ws = make({"rows": [["Steuersatz", "19 %"], ["Preis", 100]]}).active
    assert not ws.tables and ws["A1"].fill.fill_type is None


def test_headers_key_columns_and_fenced_json():
    for content in (
        {"sheets": [{"name": "A", "headers": ["Name", "Betrag"], "rows": [["Miete", 950]]}]},
        {"columns": [{"key": "n", "header": "Name"}, {"key": "b", "header": "Betrag"}], "rows": [{"n": "Miete", "b": 950}]},
        '```json\n{"rows": [["Name", "Betrag"], ["Miete", 950],]}\n```',
    ):
        ws = make(content).active
        assert values(ws) == [["Name", "Betrag"], ["Miete", 950]], content


def test_broken_json_is_reported_instead_of_written_as_text():
    with pytest.raises(outbox.FileError, match="kein gültiges JSON"):
        outbox.render("t.xlsx", '{"rows": [["a", "b"]', "T")


@pytest.mark.parametrize(("given", "stored"), [
    ("=SUMME(B2:B5)", "=SUM(B2:B5)"),
    ('=WENN(A2>0;"ja; nein";0,5)', '=IF(A2>0,"ja; nein",0.5)'),
    ("=A3*1,19", "=A3*1.19"),
    ("=SUM(1,2)", "=SUM(1,2)"),
    ("=RUNDEN(A1*1,19;2)", "=ROUND(A1*1.19,2)"),
    ("=SVERWEIS(A2;'Preise; alt'!A:B;2;FALSCH)", "=VLOOKUP(A2,'Preise; alt'!A:B,2,FALSE)"),
    ("=XLOOKUP(A2,B:B,C:C)", "=_xlfn.XLOOKUP(A2,B:B,C:C)"),
    ("=SUMME(Januar!B2;Februar!B2)", "=SUM(Januar!B2,Februar!B2)"),
])
def test_german_formulas_are_stored_in_english(given, stored):
    assert sheetlayout.english_formula(given) == stored


def test_translated_formula_is_still_checked_for_danger():
    ws = make({"rows": [["x"], ['=WEBDIENST("http://example.invalid")']]}).active
    assert ws["A2"].data_type == "s"


def test_markdown_in_cells_and_more_number_notations():
    ws = make({"rows": [["**Name**", "Wert"], ["**Gesamtwert**", "$1,200.50"], ["[Seite](https://example.org)", "12,5 kWh"], ["`code`", "€ 3,50"]]}).active
    assert [r[0] for r in values(ws)] == ["Name", "Gesamtwert", "Seite", "code"]
    assert ws["A2"].font.b and ws["A3"].hyperlink.target == "https://example.org"
    assert ws["B2"].value == 1200.5 and ws["B2"].number_format == '"$"#,##0.00'
    assert ws["B3"].value == 12.5 and ws["B3"].number_format == '#,##0.0 "kWh"'
    assert ws["B4"].value == 3.5 and ws["B4"].number_format == outbox.EURO_FORMAT


def test_markdown_tables_keep_formulas_and_work_without_separator():
    ws = make("## Rechnung\n\nSo setzt es sich zusammen:\n\n|Menge|Preis|Summe|\n|-|-|-|\n|2|3|=A2*B2*1|\n").active
    assert ws.title == "Rechnung" and ws["C2"].value == "=A2*B2*1"
    assert [b[0] for b in md.parse("| a | b |\n| 1 | 2 |\n| 3 | 4 |")] == ["table"]
    assert md.plain(md.inline("2*3*4 ist *wirklich* viel")) == "2*3*4 ist wirklich viel"


def test_chart_follows_a_table_below_a_title():
    ws = make({"rows": [["Titel"], [], ["Monat", "kWh"], ["Jan", 3], ["Feb", 4]], "charts": [{"type": "column"}]}).active
    assert len(refs(ws)) == 1
    book = outbox.render("c.xlsx", json.dumps({"rows": [["Titel"], [], ["Monat", "kWh"], ["Jan", 3], ["Feb", 4]], "charts": [{"type": "column"}]}), "T")[0]
    import zipfile

    chart = zipfile.ZipFile(io.BytesIO(book)).read("xl/charts/chart1.xml").decode()
    assert "'!B3<" in chart and "$A$4:$A$5" in chart


def _edit(content, ops):
    from app import fileedit

    data = outbox.render("t.xlsx", json.dumps(content), "T")[0]
    ctx = fileedit.Context()
    result, _ = fileedit.edit_xlsx(data, ops, ctx)
    return openpyxl.load_workbook(io.BytesIO(result)), result, ctx


BOOK = {"rows": [["Posten", "Betrag"], ["a", 1], ["b", 2]]}


def test_editing_keeps_tables_consistent():
    wb, _, _ = _edit(BOOK, [{"op": "set_range", "start": "A4", "rows": [["c", 3]]}, {"op": "set_cell", "cell": "C1", "value": "**Notiz**"}])
    [table] = wb.active.tables.values()
    assert table.ref == "A1:C4" and [c.name for c in table.tableColumns] == ["Posten", "Betrag", "Notiz"]
    wb, _, _ = _edit(BOOK, [{"op": "set_cell", "cell": "B1", "value": "Euro"}, {"op": "insert_rows", "at": 1, "count": 2}])
    [table] = wb.active.tables.values()
    assert table.ref == "A3:B5" and table.autoFilter.ref == "A3:B5" and [c.name for c in table.tableColumns] == ["Posten", "Euro"]
    wb, _, ctx = _edit(BOOK, [{"op": "delete_rows", "at": 1}])
    assert not wb.active.tables and any("Tabelle1" in note for note in ctx.notes)


def test_added_sheet_gets_a_table_and_reading_names_it():
    from app import fileedit, office

    wb, result, _ = _edit(BOOK, [{"op": "add_sheet", "name": "Neu", "rows": [["A", "B"], [1, "=SUMME(A2:A2)"]]}])
    assert [t.ref for t in wb["Neu"].tables.values()] == ["A1:B2"] and wb["Neu"]["B2"].value == "=SUM(A2:A2)"
    assert "Excel-Tabellen: Tabelle1 (A1:B3)" in fileedit.read_xlsx(result, None)
    assert "=SUM(A2:A2)" in office.xlsx_to_text(result, 10_000)


def test_word_tables_have_widths_right_aligned_numbers_and_repeating_header():
    docx = pytest.importorskip("docx")
    text = "| Position | Beschreibung | Summe |\n|-|-|-|\n| 1 | Ein langer Text über einen Switch mit 48 Ports | 900,00 € |\n| **Summe** | | 900,00 € |\n"
    table = docx.Document(io.BytesIO(outbox.render("t.docx", text, "T")[0])).tables[0]
    assert table.columns[1].width > table.columns[0].width
    assert table.cell(1, 2).paragraphs[0].alignment == 2 and table.cell(1, 1).paragraphs[0].alignment is None
    assert "w:tblHeader" in table.rows[0]._tr.xml and table.cell(2, 0).paragraphs[0].runs[0].bold


def test_editing_word_turns_markdown_into_formatting():
    docx = pytest.importorskip("docx")
    from app import fileedit

    data = outbox.render("t.docx", "# Titel\n\nText.\n\n| A | B |\n|---|---|\n| 1 | 2 |\n", "T", theme="wald")[0]
    result, _ = fileedit.edit_docx(data, [
        {"op": "set_cell", "table": 1, "row": 2, "col": 1, "text": "**neu**"},
        {"op": "append", "text": "## Nachtrag\n\nWir liefern **kostenlos**:\n\n- Etiketten\n\n| Teil | Anzahl |\n|---|---|\n| Halter | 4 |"},
        {"op": "insert_paragraph", "after": 1, "text": "Hinweis: *wichtig*"},
    ], fileedit.Context())
    doc = docx.Document(io.BytesIO(result))
    texts = [p.text for p in doc.paragraphs]
    assert "Nachtrag" in texts and "Wir liefern kostenlos:" in texts and texts[1] == "Hinweis: wichtig"
    assert not any("**" in t or t.startswith(("#", "- ")) for t in texts)
    assert len(doc.tables) == 2 and doc.tables[0].cell(1, 0).paragraphs[0].runs[0].bold
    assert design_head("wald") in doc.tables[1].cell(0, 0)._tc.xml  # neue Tabelle in der Farbe der vorhandenen
    assert next(p for p in doc.paragraphs if p.text == "Etiketten").style.name == "List Bullet"


def design_head(theme):
    from app import design

    return design.THEMES[theme].head
