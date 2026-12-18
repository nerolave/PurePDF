"""B04: the title of a new table, high on its page, was taken for a page header: the two tables
were joined, title and header lost."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, tableaux
from fixtures import e74_pdfs as F


def _whole(*parts) -> tuple[list, list]:
    """Pages of the joined table and its texts; one part per page: (rows, top, title or None)."""
    doc = pymupdf.open()
    for n, (rows, top, title) in enumerate(parts):
        page = F.new_page(doc)
        F.write(page, 270, 815, f"Page {n + 1} sur {len(parts)}", 9)
        if title:
            F.write(page, 72, *title)
        F.draw(page, rows, top, bold_head=True)
    document.close()
    document.open_bytes(F.done(doc), name="x.pdf")
    got = tableaux.whole(0, 1)
    return [p["page"] for p in got["pieces"]], [[c and c["text"] for c in row] for row in got["rows"]]


HEADER = ["Nom", "Ville", "Pays", "Code"]
ONE = [HEADER, ["Durand", "Lille", "France", "FR"], ["Peeters", "Gand", "Belgique", "BE"]]
TWO = [HEADER, ["Rossi", "Turin", "Italie", "IT"], ["Weber", "Bonn", "Allemagne", "DE"]]


def test_a_title_met_on_one_page_only_starts_another_table():
    pages, rows = _whole((ONE, 100, None), (TWO, 90, (50, "Tableau 2. Fournisseurs")))
    assert pages == [0]
    assert rows == ONE


@pytest.mark.parametrize("title", [(50, "Tableau 1 (suite)"), (84, "Suite du tableau 1")])
def test_a_title_that_says_the_rest_joins_the_pages(title):
    pages, rows = _whole((ONE, 100, None), (TWO, 90, title))
    assert pages == [0, 1]
    assert rows == ONE + TWO[1:]


def test_the_header_of_the_pages_still_joins_them():
    """The first page has no page header, the next two have the same one."""
    top = (40, "Société Exemple, contacts")
    pages, _rows = _whole((ONE, 100, None), (TWO, 90, top), (TWO, 90, top))
    assert pages == [0, 1, 2]
