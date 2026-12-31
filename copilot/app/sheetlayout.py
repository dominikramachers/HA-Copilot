"""Aufbau eines Excel-Blatts: Titel, Tabellen und Summenzeilen erkennen, als echte Excel-Tabellen setzen und gestalten.

Gemeinsam genutzt von ``file_create`` (``outbox.render_xlsx``) und ``file_edit`` (``fileedit.edit_xlsx``).
Zeilen werden nie verschoben: Formeln der KI beziehen sich auf die Zeilennummern, die sie geschrieben hat.

Außerdem: deutsche Formeln (``=SUMME(A1;A2)``) in die Schreibweise übersetzen, die in der Datei stehen muss, und
Markdown-Zeichen (``**fett**``) aus Zellen entfernen.
"""
from __future__ import annotations

import re
from copy import copy
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from . import design

# ------------------------------------------------------------------ Formeln

# Deutsche Funktionsnamen → Namen in der Datei (Excel speichert immer englisch)
_FUNCTIONS = {
    "SUMME": "SUM", "WENN": "IF", "WENNS": "IFS", "WENNFEHLER": "IFERROR", "WENNNV": "IFNA", "MITTELWERT": "AVERAGE",
    "ANZAHL": "COUNT", "ANZAHL2": "COUNTA", "ANZAHLLEEREZELLEN": "COUNTBLANK", "ZÄHLENWENN": "COUNTIF",
    "ZÄHLENWENNS": "COUNTIFS", "SUMMEWENN": "SUMIF", "SUMMEWENNS": "SUMIFS", "MITTELWERTWENN": "AVERAGEIF",
    "MITTELWERTWENNS": "AVERAGEIFS", "SUMMENPRODUKT": "SUMPRODUCT", "PRODUKT": "PRODUCT", "SVERWEIS": "VLOOKUP",
    "WVERWEIS": "HLOOKUP", "XVERWEIS": "XLOOKUP", "VERGLEICH": "MATCH", "XVERGLEICH": "XMATCH", "INDIREKT": "INDIRECT",
    "BEREICH.VERSCHIEBEN": "OFFSET", "ZEILE": "ROW", "SPALTE": "COLUMN", "RUNDEN": "ROUND", "AUFRUNDEN": "ROUNDUP",
    "ABRUNDEN": "ROUNDDOWN", "GANZZAHL": "INT", "REST": "MOD", "POTENZ": "POWER", "WURZEL": "SQRT", "UND": "AND",
    "ODER": "OR", "NICHT": "NOT", "HEUTE": "TODAY", "JETZT": "NOW", "JAHR": "YEAR", "MONAT": "MONTH", "TAG": "DAY",
    "TAGE": "DAYS", "STUNDE": "HOUR", "DATUM": "DATE", "DATWERT": "DATEVALUE", "WOCHENTAG": "WEEKDAY",
    "KALENDERWOCHE": "WEEKNUM", "MONATSENDE": "EOMONTH", "EDATUM": "EDATE", "NETTOARBEITSTAGE": "NETWORKDAYS",
    "ARBEITSTAG": "WORKDAY", "LINKS": "LEFT", "RECHTS": "RIGHT", "TEIL": "MID", "LÄNGE": "LEN", "GROSS": "UPPER",
    "KLEIN": "LOWER", "GLÄTTEN": "TRIM", "WECHSELN": "SUBSTITUTE", "ERSETZEN": "REPLACE", "FINDEN": "FIND",
    "SUCHEN": "SEARCH", "WERT": "VALUE", "VERKETTEN": "CONCATENATE", "TEXTKETTE": "CONCAT", "TEXTVERKETTEN": "TEXTJOIN",
    "ISTLEER": "ISBLANK", "ISTZAHL": "ISNUMBER", "ISTTEXT": "ISTEXT", "ISTFEHLER": "ISERROR", "RANG": "RANK",
    "KGRÖSSTE": "LARGE", "KKLEINSTE": "SMALL", "STABW": "STDEV", "TEILERGEBNIS": "SUBTOTAL", "AGGREGAT": "AGGREGATE",
    "RMZ": "PMT", "ZINS": "RATE", "BW": "PV", "ZW": "FV", "ZZR": "NPER", "EINDEUTIG": "UNIQUE", "SORTIEREN": "SORT",
    "MAXWENNS": "MAXIFS", "MINWENNS": "MINIFS", "WEBDIENST": "WEBSERVICE",
}
_CONSTANTS = {"WAHR": "TRUE", "FALSCH": "FALSE"}
# Neuere Funktionen stehen in der Datei mit Vorsatz, sonst zeigt Excel #NAME?
_PREFIXED = {
    "XLOOKUP": "_xlfn.", "XMATCH": "_xlfn.", "IFS": "_xlfn.", "IFNA": "_xlfn.", "SWITCH": "_xlfn.", "CONCAT": "_xlfn.",
    "TEXTJOIN": "_xlfn.", "MAXIFS": "_xlfn.", "MINIFS": "_xlfn.", "DAYS": "_xlfn.", "UNIQUE": "_xlfn.",
    "SORT": "_xlfn._xlws.", "FILTER": "_xlfn._xlws.",
}
_QUOTED = re.compile(r'("(?:[^"]|"")*"|\'(?:[^\']|\'\')*\')')  # Texte und Blattnamen bleiben unangetastet
_CALL = re.compile(r"(?<![\w.!])([A-Za-zÄÖÜäöüß][A-Za-z0-9ÄÖÜäöüß.]*)(?=\()")
_WORD = re.compile(r"(?<![\w.!$])(WAHR|FALSCH)(?![\w.(!])", re.I)
_DECIMAL = re.compile(r"(?<![A-Za-z$\d.])(\d+),(\d+)(?![\d.])")


def english_formula(text: str) -> str:
    """``=SUMME(A1;A2)*1,19`` → ``=SUM(A1,A2)*1.19``. Englische Formeln bleiben, wie sie sind."""
    parts = _QUOTED.split(text)
    outside = "".join(parts[0::2])
    semicolons = ";" in re.sub(r"\{[^{}]*\}", "", outside)  # in {1;2} ist das Semikolon auch englisch gültig

    def name_of(match: re.Match) -> str:
        name = match.group(1)
        if name.startswith("_xl"):
            return name
        upper = _FUNCTIONS.get(name.upper(), name.upper())
        if upper in _PREFIXED:
            return _PREFIXED[upper] + upper
        return _FUNCTIONS.get(name.upper(), name)

    depth = 0
    for i in range(0, len(parts), 2):
        chunk = parts[i]
        if semicolons:
            chunk = _DECIMAL.sub(r"\1.\2", chunk)
            chunk = re.sub(r"\{[^{}]*\}|;", lambda m: m.group(0) if m.group(0).startswith("{") else ",", chunk)
        else:  # „=A1*1,19“: außerhalb aller Klammern kann ein Komma zwischen Ziffern nur ein Dezimalkomma sein
            pieces = re.split(r"([()])", chunk)
            for j, piece in enumerate(pieces):
                if piece == "(":
                    depth += 1
                elif piece == ")":
                    depth -= 1
                elif depth <= 0:
                    pieces[j] = _DECIMAL.sub(r"\1.\2", piece)
            chunk = "".join(pieces)
        chunk = _CALL.sub(name_of, chunk)
        parts[i] = _WORD.sub(lambda m: _CONSTANTS[m.group(1).upper()], chunk)
    return "".join(parts)


# ------------------------------------------------------------------ Markdown in Zellen

_BOLD_ALL = re.compile(r"^(\*\*|__)(?=\S)(.+?)(?<=\S)\1$", re.S)
_BOLD_PART = re.compile(r"\*\*(?=[^\s*])(.+?)(?<=[^\s*])\*\*")
_CODE_ALL = re.compile(r"^`([^`]+)`$")
_LINK_ALL = re.compile(r"^\[([^\]]+)\]\(((?:https?://|mailto:)[^)\s]+)\)$")
_LINK_PART = re.compile(r"\[([^\]]+)\]\(((?:https?://|mailto:)[^)\s]+)\)")
_BREAK = re.compile(r"<br\s*/?>", re.I)


def strip_markdown(value: Any) -> tuple[Any, bool, str | None]:
    """Zelltext ohne Markdown-Zeichen: ``(Wert, fett, Link)``. Andere Werte und Formeln bleiben unverändert."""
    if not isinstance(value, str):
        return value, False, None
    text = value.strip()
    bold = False
    whole = _BOLD_ALL.match(text)
    if whole and whole.group(1) not in whole.group(2):
        text, bold = whole.group(2), True
    if text.startswith("="):
        return text, bold, None
    link = None
    code = _CODE_ALL.match(text)
    if code:
        return code.group(1), bold, None
    single = _LINK_ALL.match(text)
    if single:
        text, link = single.group(1), single.group(2)
    else:
        text = _LINK_PART.sub(lambda m: m.group(1) if m.group(1) == m.group(2) else f"{m.group(1)} ({m.group(2)})", text)
    text = _BOLD_PART.sub(r"\1", _BREAK.sub("\n", text))
    return (text if text != value.strip() else value), bold, link


# ------------------------------------------------------------------ Aufbau erkennen

_TOTAL = re.compile(r"^(summe|gesamtsumme|gesamtkosten|gesamtbetrag|gesamt|total|zwischensumme|insgesamt|sum|subtotal|grand total)\b", re.I)
_TOTAL_WITH_FORMULA = re.compile(r"^(netto|brutto|mwst|ust|umsatzsteuer|mehrwertsteuer|saldo|ergebnis|differenz|durchschnitt|mittelwert|average|überschuss|verfügbar|übrig)", re.I)
MAX_HEADER_CHARS = 255
MAX_TABLES = 50  # je Blatt; darüber hinaus werden Blöcke nur noch gestaltet


@dataclass
class Block:
    """Zusammenhängende Zeilen (1-basiert): Kopfzeile, Daten ``first..last`` und eigene Summenzeilen bis ``end``."""

    head: int | None
    first: int
    last: int
    end: int
    left: int
    right: int
    names: dict[str, int] = field(default_factory=dict)  # Kopfname (klein) → Spalte
    numeric: set[int] = field(default_factory=set)
    dates: set[int] = field(default_factory=set)
    table: str | None = None


@dataclass
class Layout:
    blocks: list[Block]
    headings: list[int]  # Titel und Zwischenüberschriften (eine Zelle, über einer Tabelle)
    notes: list[int]     # Anmerkungen unter den Tabellen

    @property
    def main(self) -> Block | None:
        return next((b for b in self.blocks if b.head), self.blocks[0] if self.blocks else None)


def _filled(row: list[Any]) -> list[int]:
    return [c for c, v in enumerate(row, 1) if v is not None and v != ""]


def _is_formula(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("=")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _headerish(value: Any) -> bool:
    if isinstance(value, str):
        return not value.startswith("=")
    if isinstance(value, (date, datetime)):
        return True
    return isinstance(value, int) and not isinstance(value, bool) and 1900 <= value <= 2100  # Jahreszahlen als Spaltenköpfe


def is_total_label(row: list[str]) -> bool:
    """Textzeile einer Tabelle, die mit „Summe“, „Gesamt“ usw. beginnt."""
    return bool(_TOTAL.match(next((v.strip() for v in row if v.strip()), "")))


def _is_total(row: list[Any]) -> bool:
    label = next((v.strip() for v in row if isinstance(v, str) and v.strip() and not v.startswith("=")), "")
    if not any(_is_number(v) or _is_formula(v) for v in row):
        return False
    return bool(_TOTAL.match(label) or (_TOTAL_WITH_FORMULA.match(label) and any(_is_formula(v) for v in row)))


def analyze(grid: list[list[Any]]) -> Layout:
    """``grid``: Zellwerte zeilenweise. Leerzeilen trennen Blöcke; einzelne Zellen davor sind Überschriften."""
    filled = [_filled(row) for row in grid]
    width = max((len(f) for f in filled), default=0)
    last_wide = max((i for i, f in enumerate(filled) if len(f) > 1), default=-1)
    blocks: list[Block] = []
    headings: list[int] = []
    notes: list[int] = []
    i = 0
    while i < len(grid):
        if not filled[i]:
            i += 1
            continue
        end = i
        while end + 1 < len(grid) and filled[end + 1]:
            end += 1
        start = i
        if width > 1:
            while start <= end and len(filled[start]) == 1 and isinstance(grid[start][filled[start][0] - 1], str) and not _is_formula(grid[start][filled[start][0] - 1]):
                if start < last_wide:
                    headings.append(start + 1)
                elif blocks:
                    notes.append(start + 1)
                else:
                    break
                start += 1
        if start <= end:
            left = min(min(filled[r]) for r in range(start, end + 1))
            right = max(max(filled[r]) for r in range(start, end + 1))
            top = [grid[start][c - 1] for c in filled[start]]
            has_head = end > start and all(_headerish(v) for v in top) and any(isinstance(v, str) for v in top)
            first = start + 1 if has_head else start
            last = end
            while last > first and _is_total(grid[last]):
                last -= 1
            block = Block(start + 1 if has_head else None, first + 1, last + 1, end + 1, left, right)
            for c in range(left, right + 1):
                kinds, dated = set(), set()
                for r in range(first, last + 1):
                    value = grid[r][c - 1] if c <= len(grid[r]) else None
                    if value is not None and value != "":
                        kinds.add(_is_number(value) or _is_formula(value))
                        dated.add(isinstance(value, (date, datetime)))
                if kinds == {True}:
                    block.numeric.add(c)
                if dated == {True}:
                    block.dates.add(c)
            blocks.append(block)
        i = end + 1
    return Layout(blocks, headings, notes)


# ------------------------------------------------------------------ Excel-Tabellen

def table_names(wb) -> set[str]:
    return {name.lower() for ws in wb.worksheets for name in ws.tables}


def _free_name(wb) -> str:
    used = table_names(wb)
    n = 1
    while f"tabelle{n}" in used:
        n += 1
    return f"Tabelle{n}"


def header_names(ws, row: int, left: int, right: int) -> list[str]:
    """Kopfzellen als eindeutige, nicht leere Texte (Excel verlangt das für Tabellen) – in die Zellen zurückgeschrieben."""
    names: list[str] = []
    used: set[str] = set()
    for n, col in enumerate(range(left, right + 1), 1):
        cell = ws.cell(row=row, column=col)
        raw = cell.value
        text = raw.strftime("%d.%m.%Y") if isinstance(raw, (date, datetime)) else "" if raw is None else str(raw)
        text = " ".join(text.split())[:MAX_HEADER_CHARS] or f"Spalte{n}"
        base, k = text, 2
        while text.lower() in used:
            text = f"{base[:MAX_HEADER_CHARS - 4]} {k}"
            k += 1
        used.add(text.lower())
        cell.value = text
        cell.data_type = "s"
        names.append(text)
    return names


def add_table(wb, ws, head: int, last: int, left: int, right: int) -> str:
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo

    header_names(ws, head, left, right)
    name = _free_name(wb)
    table = Table(displayName=name, ref=f"{get_column_letter(left)}{head}:{get_column_letter(right)}{last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True, showColumnStripes=False, showFirstColumn=False, showLastColumn=False)
    ws.add_table(table)
    return name


def theme_workbook(wb, theme: design.Theme) -> None:
    """Die Markenfarbe als Akzentfarbe der Arbeitsmappe: so passen die Excel-Tabellenformate zum gewählten Thema."""
    from openpyxl.writer.theme import theme_xml

    xml = theme_xml.decode() if isinstance(theme_xml, bytes) else theme_xml
    xml = re.sub(r'(<a:accent1>\s*<a:srgbClr val=")[0-9A-Fa-f]{6}', rf"\g<1>{theme.head.upper()}", xml, count=1)
    wb.loaded_theme = xml.encode("utf-8")


# ------------------------------------------------------------------ Gestalten

def with_font(cell, **changes: Any) -> None:
    """Schrift einer Zelle ändern, ohne ihre übrigen Angaben (Schriftart, Größe) zu verlieren."""
    font = copy(cell.font)
    for key, value in changes.items():
        setattr(font, key, value)
    cell.font = font


def _shown_length(value: Any, fmt: str) -> int:
    if value is None:
        return 0
    if isinstance(value, (date, datetime)):
        return 10
    if _is_formula(value):
        return 10
    if _is_number(value):
        if "%" in fmt:
            return 7
        if "#,##0" in fmt:
            extra = re.findall(r'"([^"]*)"', fmt)
            return len(f"{value:,.2f}") + (len(extra[0]) + 1 if extra else 0)
    return max(len(line) for line in str(value).split("\n"))


def style(wb, ws, theme: design.Theme, *, stripes: bool = False) -> Layout:
    """Das gefüllte Blatt gestalten: Überschriften, echte Excel-Tabellen, Summenzeilen, Spaltenbreiten, Fixierung.

    ``stripes=True`` färbt jede zweite Zeile zusätzlich fest ein (für Programme, die Excel-Tabellenformate nicht zeigen).
    """
    from openpyxl.styles import Alignment, Border, PatternFill, Side
    from openpyxl.styles.colors import Color

    grid = [[cell.value for cell in row] for row in ws.iter_rows(min_row=1, max_row=ws.max_row, min_col=1, max_col=ws.max_column)]
    layout = analyze(grid)
    head_fill = PatternFill("solid", fgColor=theme.head)
    band_fill = PatternFill("solid", fgColor=theme.surface)
    top_line = Border(top=Side(style="medium", color=theme.head))

    for block in layout.blocks:
        for row in range(block.first, block.end + 1):
            total = row > block.last
            striped = stripes and not total and block.head and block.last > block.first and (row - block.head) % 2 == 0
            for col in range(block.left, block.right + 1):
                cell = ws.cell(row=row, column=col)
                if total:
                    with_font(cell, b=True)
                    cell.border = top_line
                    cell.fill = band_fill
                elif striped:
                    cell.fill = band_fill
        if block.head is None:
            continue
        # eine Excel-Tabelle braucht Text in der Kopfzeile; Datumsköpfe bleiben Datum und damit ohne Tabelle
        dated = any(isinstance(ws.cell(row=block.head, column=c).value, (date, datetime)) for c in range(block.left, block.right + 1))
        if not dated and len(ws.tables) < MAX_TABLES:
            block.table = add_table(wb, ws, block.head, block.last, block.left, block.right)
        for col in range(block.left, block.right + 1):
            cell = ws.cell(row=block.head, column=col)
            if cell.value is not None:
                block.names.setdefault(str(cell.value).strip().lower(), col)
            with_font(cell, b=True, color=Color("00FFFFFF"))
            cell.fill = head_fill
            cell.alignment = Alignment(horizontal="right" if col in block.numeric | block.dates else None, vertical="top", wrap_text=cell.alignment.wrap_text)

    for n, row in enumerate(layout.headings):
        for cell in ws[row]:
            if cell.value is not None:
                with_font(cell, b=True, sz=15 if n == 0 and row == 1 else 12, color=Color("00" + theme.dark))
                cell.alignment = Alignment(vertical="top")
    for row in layout.notes:
        for cell in ws[row]:
            if cell.value is not None:
                with_font(cell, i=True, color=Color("00" + theme.grey))
                cell.alignment = Alignment(vertical="top")

    set_widths(ws, layout, min(ws.max_row, 300))
    main = next((b for b in layout.blocks if b.head), None)
    if main and main.head <= 12:  # ein Kopf weit unten ließe sich nicht sinnvoll fixieren
        ws.freeze_panes = f"A{main.head + 1}"
        ws.print_title_rows = f"{main.head}:{main.head}"
    return layout


def set_widths(ws, layout: Layout, rows: int) -> None:
    """Spaltenbreiten nach Inhalt; Überschriften und Anmerkungen laufen über die Nachbarzellen und zählen nicht mit."""
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter

    loose = set(layout.headings) | set(layout.notes)
    heads = {b.head for b in layout.blocks if b.head}
    widths: dict[int, int] = {}
    for r in range(1, rows + 1):
        if r in loose:
            continue
        for cell in ws[r]:
            if cell.value is not None:
                length = _shown_length(cell.value, cell.number_format) + (3 if r in heads else 0)  # Platz für den Filterknopf
                widths[cell.column] = max(widths.get(cell.column, 0), length)
    numeric = {c for b in layout.blocks for c in b.numeric}
    for col, length in widths.items():
        width = max(8, min(length + 2, 50))
        ws.column_dimensions[get_column_letter(col)].width = max(width, 15) if col in numeric else width
        if length + 2 > 50:
            for r in range(1, ws.max_row + 1):
                cell = ws.cell(row=r, column=col)
                if r not in loose and isinstance(cell.value, str) and not _is_formula(cell.value) and len(cell.value) > 46:
                    cell.alignment = Alignment(horizontal=cell.alignment.horizontal, vertical="top", wrap_text=True)


# ------------------------------------------------------------------ Tabellen beim Bearbeiten mitführen

def shift_tables(ws, *, rows: bool, at: int, count: int, insert: bool) -> list[str]:
    """Nach ``insert_rows``/``delete_rows`` (bzw. Spalten) die Bereiche der Excel-Tabellen nachziehen – openpyxl tut das nicht.

    Gibt die Namen der Tabellen zurück, die dabei entfallen sind.
    """
    from openpyxl.utils import get_column_letter, range_boundaries

    removed: list[str] = []
    for name in list(ws.tables):
        table = ws.tables[name]
        c1, r1, c2, r2 = range_boundaries(table.ref)
        low, high = (r1, r2) if rows else (c1, c2)
        if insert:
            if at <= low:
                low, high = low + count, high + count
            elif at <= high:
                high += count
        else:
            end = at + count - 1
            header_gone = rows and at <= r1 <= end
            removed_before = max(0, min(end, low - 1) - at + 1)
            inside = max(0, min(end, high) - max(at, low) + 1)
            low, high = low - removed_before, high - removed_before - inside
            if header_gone or high < low + (1 if rows else 0):
                del ws.tables[name]
                removed.append(name)
                continue
        if rows:
            r1, r2 = low, high
        else:
            c1, c2 = low, high
        table.ref = f"{get_column_letter(c1)}{r1}:{get_column_letter(c2)}{r2}"
    return removed


def grow_tables(ws, written: set[tuple[int, int]]) -> None:
    """Werte direkt unter oder rechts neben einer Excel-Tabelle gehören dazu (so verhält sich auch Excel)."""
    from openpyxl.utils import get_column_letter, range_boundaries

    others = [range_boundaries(t.ref) for t in ws.tables.values()]
    for table in ws.tables.values():
        if table.totalsRowCount:
            continue
        own = range_boundaries(table.ref)
        c1, r1, c2, r2 = own

        def free(col: int, row: int) -> bool:
            return not any(b != own and b[0] <= col <= b[2] and b[1] <= row <= b[3] for b in others)

        while (r1, c2 + 1) in written and ws.cell(r1, c2 + 1).value is not None and free(c2 + 1, r1):
            c2 += 1
        while any((r2 + 1, c) in written and ws.cell(r2 + 1, c).value is not None for c in range(c1, c2 + 1)):
            row = [ws.cell(r2 + 1, c).value for c in range(c1, c2 + 1)]
            if _is_total(row) or not all(free(c, r2 + 1) for c in range(c1, c2 + 1)):
                break
            r2 += 1
        table.ref = f"{get_column_letter(c1)}{r1}:{get_column_letter(c2)}{r2}"


def sync_tables(wb) -> None:
    """Vor dem Speichern: Spaltennamen der Tabellen passen zu den Kopfzellen (sonst meldet Excel eine defekte Datei)."""
    from openpyxl.utils import range_boundaries
    from openpyxl.worksheet.filters import AutoFilter
    from openpyxl.worksheet.table import TableColumn

    for ws in wb.worksheets:
        for name in list(ws.tables):
            table = ws.tables[name]
            if table.headerRowCount == 0:
                continue
            c1, r1, c2, r2 = range_boundaries(table.ref)
            if all(ws.cell(r, c).value is None for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)):
                del ws.tables[name]  # vollständig geleert
                continue
            names = header_names(ws, r1, c1, c2)
            if not table.tableColumns:
                continue  # neu angelegt: openpyxl füllt die Spalten beim Speichern
            if [col.name for col in table.tableColumns] != names:
                old = {col.name: col for col in table.tableColumns}
                columns = []
                for n, text in enumerate(names, 1):
                    column = old.get(text) or (table.tableColumns[n - 1] if len(table.tableColumns) == len(names) else TableColumn(id=n, name=text))
                    column.id, column.name = n, text
                    columns.append(column)
                table.tableColumns = columns
            if table.autoFilter is not None:
                last = r2 - (table.totalsRowCount or 0)
                ref = table.ref.split(":")[0] + ":" + table.ref.split(":")[1].rstrip("0123456789") + str(last)
                table.autoFilter = table.autoFilter if table.autoFilter.ref == ref else AutoFilter(ref=ref)
