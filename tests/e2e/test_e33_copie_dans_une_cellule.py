"""A selection inside one cell copies its words, not the whole cell (reported 2026-12-11).

Framed boxes side by side (a form, an invoice) are found as the cells of a table. A word or a
few words chosen in one of them, then Ctrl+C, used to put the whole text of the box in the
clipboard. The cell « Rue des / Lilas » of the table « wrapped » (tests/fixtures/e33_pdfs.py)
holds two lines: a part of it must give only that part. A selection over several cells stays a
table (test_e33_tableau.py::test_a_selection_over_cells_copies_a_table).
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e33_pdfs as F

IN_TABLE = (120, 111)


def _open_with_tables(page, server):
    F.open_pdf(page, server, F.table_pdf("wrapped"), "tableau.pdf", 1)
    # the tables of the page are read: the menu of a cell offers « Copier le tableau »
    F.right_click(page, 0, *IN_TABLE)
    expect(F.menu(page).get_by_role("menuitem", name="Copier le tableau")).to_be_visible()
    page.keyboard.press("Escape")
    return F.words(page)


def test_two_words_of_a_cell_copy_those_words(page, server):
    words = _open_with_tables(page, server)
    F.clear_clipboard(page)
    F.drag_select(page, words.filter(has_text="Rue").first, words.filter(has_text="des").first)
    page.keyboard.press("Control+c")
    got = F.read_clipboard(page, "text/plain")
    assert got["text/plain"] == "Rue des"
    assert "text/html" not in got or "<table" not in got["text/html"]


def test_a_word_taken_by_a_double_click_copies_that_word(page, server):
    words = _open_with_tables(page, server)
    F.clear_clipboard(page)
    box = words.filter(has_text="Lilas").first.bounding_box()
    page.mouse.dblclick(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.keyboard.press("Control+c")
    got = F.read_clipboard(page, "text/plain")
    assert got["text/plain"] == "Lilas"
