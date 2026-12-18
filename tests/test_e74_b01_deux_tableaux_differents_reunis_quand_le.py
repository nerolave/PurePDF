"""B01: two tables whose header has an empty corner (a table read both ways) were joined, the
second header in the middle of the figures."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, tableaux
from fixtures import e74_pdfs as F


def _whole(bold, *parts) -> tuple[list, list]:
    """Pages of the joined table and its texts; one part per page: (rows, top, title or None)."""
    doc = pymupdf.open()
    for n, (rows, top, title) in enumerate(parts):
        page = F.new_page(doc)
        F.write(page, 270, 815, f"Page {n + 1} sur {len(parts)}", 9)
        if title:
            F.write(page, 72, *title)
        F.draw(page, rows, top, bold_head=bold)
    document.close()
    document.open_bytes(F.done(doc), name="x.pdf")
    got = tableaux.whole(0, 1)
    return [p["page"] for p in got["pieces"]], [[c and c["text"] for c in row] for row in got["rows"]]


SALES = [["", "Ventes", "Achats", "Marge"], ["Nord", "10", "20", "30"], ["Sud", "11", "21", "31"]]
PLACES = [["", "Effectif", "Surface", "Loyer"], ["Paris", "5", "200", "900"], ["Lyon", "7", "300", "800"]]


@pytest.mark.parametrize("bold", [True, False])
def test_two_headers_with_an_empty_corner_are_two_tables(bold):
    pages, rows = _whole(bold, (SALES, 100, None), (PLACES, 90, None))
    assert pages == [0]
    assert rows == SALES


@pytest.mark.parametrize("bold", [True, False])
def test_the_same_header_with_an_empty_corner_is_kept_once(bold):
    more = [SALES[0], ["Est", "1", "2", "3"], ["Ouest", "4", "5", "6"]]
    pages, rows = _whole(bold, (SALES, 100, None), (more, 90, None))
    assert pages == [0, 1]
    assert rows == SALES + more[1:]


def test_a_row_of_the_next_page_with_an_empty_first_cell_goes_on():
    """A group whose name is not written again: the row is no header."""
    more = [["", "12", "22", "32"], ["Ouest", "4", "5", "6"]]
    pages, rows = _whole(False, (SALES, 100, None), (more, 90, None))
    assert pages == [0, 1]
    assert rows == SALES + more
