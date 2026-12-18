"""B02: a table without a header lost a row of data when the next page starts by the same row.
A word of a header is not met again under it: a row whose words are is a row of data."""

from __future__ import annotations

import pymupdf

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
        F.draw(page, rows, top, bold_head=False)
    document.close()
    document.open_bytes(F.done(doc), name="x.pdf")
    got = tableaux.whole(0, 1)
    return [p["page"] for p in got["pieces"]], [[c and c["text"] for c in row] for row in got["rows"]]


ONE = [["Lundi", "Repos", "Matin", "Oui"], ["Mardi", "Garde", "Soir", "Non"], ["Mercredi", "Repos", "Soir", "Oui"]]
TWO = [["Lundi", "Repos", "Matin", "Oui"], ["Jeudi", "Garde", "Soir", "Non"], ["Vendredi", "Garde", "Matin", "Non"]]


def test_the_same_row_of_words_at_the_top_of_two_pages_is_kept():
    pages, rows = _whole((ONE, 100, None), (TWO, 90, None))
    assert pages == [0, 1]
    assert rows == ONE + TWO


def test_a_plain_header_of_words_is_still_kept_once():
    header = ["Jour", "Service", "Moment", "Présent"]
    pages, rows = _whole(([header] + ONE, 100, None), ([header] + TWO, 90, None))
    assert pages == [0, 1]
    assert rows == [header] + ONE + TWO
