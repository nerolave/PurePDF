"""B05: a bold header that holds figures (days, months) came back at each page of the table."""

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
        F.draw(page, rows, top, bold_head=True)
    document.close()
    document.open_bytes(F.done(doc), name="x.pdf")
    got = tableaux.whole(0, 1)
    return [p["page"] for p in got["pieces"]], [[c and c["text"] for c in row] for row in got["rows"]]


HEADER = ["Agent", "1", "2", "3"]
ONE = [HEADER, ["Luc", "x", "y", "z"], ["Eve", "x", "x", "z"]]
TWO = [HEADER, ["Max", "y", "y", "z"], ["Zoé", "x", "z", "z"]]


def test_a_bold_header_of_figures_is_kept_once():
    pages, rows = _whole((ONE, 100, None), (TWO, 90, None))
    assert pages == [0, 1]
    assert rows == ONE + TWO[1:]
