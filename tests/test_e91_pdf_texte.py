"""Step 91: the tables of a page of text that came out empty, cut or in one cell. Made up tables only,
drawn as the programs of the real ones draw them."""

from __future__ import annotations

import zipfile

import pymupdf
import pytest

from app.engine import document, grille, partage, selection, tableaux
from app.engine.document import DocumentError

XS = [60, 200, 280, 370, 470]
HEAD = ["Support", "Date", "Cours", "Montant"]
ROWS = [["Fonds Azur 12", "03/02/2031", "12,50 EUR", "1 250,00 EUR"],
        ["Fonds Brume", "04/02/2031", "8,10 EUR", "405,00 EUR"],
        ["Fonds Cime 7", "05/02/2031", "101,00 EUR", "2 020,00 EUR"]]


def _page():
    doc = pymupdf.open()
    return doc, doc.new_page(width=595, height=842)


def _write(page, row, y, xs=XS, size=9):
    for x, text in zip(xs, row):
        if text:
            page.insert_text((x + 4, y), text, fontsize=size)


def _open(doc):
    document.open_bytes(doc.tobytes(), "tableau.pdf")


def _texts(table):
    return [[c and c["text"].replace("\xa0", " ") for c in row] for row in table["rows"]]


def _ruled(page, y0, y1, xs=XS):
    for y in (y0, y1):
        page.draw_line((xs[0], y), (xs[-1], y), width=0.5)
    for x in xs:
        page.draw_line((x, y0), (x, y1), width=0.5)


def _banded(page, top=100):
    """A header with lines, then rows shaded by strokes as thick as they are high."""
    _ruled(page, top, top + 30)
    for n in range(len(ROWS)):
        y = top + 30 + 18 * n + 9
        for a, b in zip(XS, XS[1:]):
            page.draw_line((a, y), (b, y), width=18, color=(0.86, 0.8, 0.84) if n % 2 else (0.75, 0.65, 0.7))
    _write(page, HEAD, top + 18)
    for n, row in enumerate(ROWS):
        _write(page, row, top + 30 + 18 * n + 12)


def test_the_rows_shaded_by_thick_strokes_are_in_the_table():
    doc, page = _page()
    _banded(page)
    _open(doc)
    (table,) = selection.tables(0)["tables"]
    assert _texts(table) == [HEAD, *ROWS]


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_the_place_of_the_shaded_rows_on_a_turned_page(rotation):
    doc, page = _page()
    _banded(page)
    page.set_rotation(rotation)
    _open(doc)
    found = selection.tables(0)["tables"]
    with document.locked() as opened:
        shown = pymupdf.Rect(60, 100, 470, 184) * opened[0].rotation_matrix
    assert len(found) == 1 and abs(pymupdf.Rect(found[0]["bbox"]) - shown) < 4


def test_rows_without_lines_under_a_header_with_lines_have_their_cells():
    """The box of the table goes round its rows: they came as one cell over the four columns."""
    doc, page = _page()
    _ruled(page, 100, 130)
    page.draw_rect((XS[0], 100, XS[-1], 250), width=0.5)
    _write(page, HEAD, 118)
    _write(page, ["Actions"], 146)
    for n, row in enumerate(ROWS):
        y = 166 + 28 * n
        _write(page, [row[0]], y - 5)
        _write(page, ["Gestion Exemple"], y + 5)
        _write(page, ["", *row[1:]], y)
    _open(doc)
    (table,) = selection.tables(0)["tables"]
    assert _texts(table) == [HEAD, ["Actions", "", "", ""],
                             *[[row[0] + "\nGestion Exemple", *row[1:]] for row in ROWS]]


def test_rows_under_a_header_closed_by_its_own_box_are_in_the_table():
    doc, page = _page()
    _ruled(page, 100, 130)
    _write(page, HEAD, 118)
    for n, row in enumerate(ROWS):
        _write(page, row, 146 + 16 * n)
    page.insert_text((64, 146 + 16 * 3), "Ces montants sont donnés pour information, sans aucune garantie de leur valeur future.", fontsize=9)
    _open(doc)
    (table,) = selection.tables(0)["tables"]
    assert _texts(table) == [HEAD, *ROWS]


def test_a_paragraph_under_a_header_stays_out():
    doc, page = _page()
    _ruled(page, 100, 130)
    _write(page, HEAD, 118)
    for n in range(4):
        page.insert_text((64, 146 + 12 * n), "Le support choisi suit la valeur de 12 fonds, et la part de chacun change avec le marché.", fontsize=9)
    _open(doc)
    found = selection.tables(0)["tables"]
    assert [_texts(t) for t in found] == [[HEAD]]


def test_a_cell_of_several_lines_beside_a_value_stays_one_row():
    doc, page = _page()
    for y in (100, 120, 170, 190):
        page.draw_line((XS[0], y), (XS[-1], y), width=0.5)
    for x in XS:
        page.draw_line((x, 100), (x, 190), width=0.5)
    _write(page, HEAD, 114)
    for n, text in enumerate(("Fonds Azur 12", "à capital garanti", "en 2040")):
        _write(page, [text], 134 + 12 * n)
    _write(page, ["", *ROWS[0][1:]], 146)
    _write(page, ROWS[1], 184)
    _open(doc)
    (table,) = selection.tables(0)["tables"]
    assert _texts(table) == [HEAD, ["Fonds Azur 12\nà capital garanti\nen 2040", *ROWS[0][1:]], ROWS[1]]


def test_values_stacked_in_a_row_are_as_many_rows():
    """An invoice: lines between the columns, none between the rows."""
    doc, page = _page()
    for y in (100, 120, 190):
        page.draw_line((XS[0], y), (XS[-1], y), width=0.5)
    for x in XS:
        page.draw_line((x, 100), (x, 190), width=0.5)
    _write(page, HEAD, 114)
    for n, row in enumerate(ROWS):
        _write(page, row, 138 + 16 * n)
    _open(doc)
    (table,) = selection.tables(0)["tables"]
    assert _texts(table) == [HEAD, *ROWS]


@pytest.mark.parametrize("rotate", [90, 270])
def test_a_table_whose_text_goes_along_the_page_is_read_upright(rotate):
    source, page = _page()
    _ruled(page, 100, 130)
    for n in range(1, 4):
        _ruled(page, 130 + 18 * (n - 1), 130 + 18 * n)
    _write(page, HEAD, 118)
    for n, row in enumerate(ROWS):
        _write(page, row, 142 + 18 * n)
    doc = pymupdf.open()
    lying = doc.new_page(width=842, height=595)
    lying.show_pdf_page(lying.rect, source, 0, rotate=rotate)
    _open(doc)
    (table,) = selection.tables(0)["tables"]
    assert _texts(table) == [HEAD, *ROWS]
    with document.locked() as opened:
        shown = opened[0]
        for row, boxes in zip(table["rows"], table["cells"]):
            for cell, box in zip(row, boxes):
                inside = shown.get_text("text", clip=pymupdf.Rect(box) + (-1, -1, 1, 1)).split()
                assert "".join(inside) == "".join(cell["text"].split())


def test_the_paragraph_over_a_table_without_lines_is_cut_off():
    long = {"text": "Vous trouverez dans le tableau qui suit le détail de vos versements de cette année civile.", "cs": 1, "rs": 1}
    empty = {"text": "", "cs": 1, "rs": 1}

    def cell(text):
        return {"text": text, "cs": 1, "rs": 1}

    rows = [[long, empty], [cell("Janvier"), cell("12,00")], [cell("Mars"), cell("15,00")], [empty, long]]
    cells = [[(60, 100 + 20 * r, 300, 120 + 20 * r), (300, 100 + 20 * r, 400, 120 + 20 * r)] for r in range(4)]
    table = {"bbox": (60, 100, 400, 180), "rows": rows, "cells": cells, "lined": False}
    out = grille.refit(table, [], 800)
    assert out["rows"] == rows[1:3] and out["bbox"] == (60, 120, 400, 160)
    assert grille.refit({**table, "lined": True}, [], 800)["rows"] == rows  # its lines say what it holds


def test_a_header_alone_does_not_go_to_excel_in_silence():
    doc, page = _page()
    _ruled(page, 100, 130)
    _write(page, HEAD, 118)
    _open(doc)
    with pytest.raises(DocumentError) as e:
        partage.prepare("excel")
    assert e.value.code == "share_no_table" and e.value.extra["empty"] == 1
    document.close()
    _banded(page, 300)
    _open(doc)
    made = partage.prepare("excel")
    assert (made["tables"], made["empty"]) == (1, 1)
    with zipfile.ZipFile(made["path"]) as pack:
        sheet = pack.read("xl/worksheets/sheet1.xml").decode()
    assert sheet.count("<row ") == 4 and "Fonds Cime 7" in sheet


def test_a_frame_round_a_text_is_not_a_table_left_out():
    cell = {"text": "Votre conseiller", "cs": 1, "rs": 1}
    assert not tableaux.is_header([[cell, {"text": "", "cs": 1, "rs": 1}]])
