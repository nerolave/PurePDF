"""A word among figures at the top of the third page is data: the bold header is on the first page."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, tableaux
from fixtures import e74_pdfs as F


def whole(pages, deco=None, cols=None, bold=lambda n: True):
    """The pages and the number of rows of the first table."""
    doc = pymupdf.open()
    for n, rows in enumerate(pages):
        page = F.new_page(doc)
        if deco:
            deco(page, n)
        F.draw(page, rows, 100, cols=cols, bold_head=bold(n))
    document.close()
    document.open_bytes(F.done(doc), name="x.pdf")
    got = tableaux.whole(0, 1)
    return [p["page"] for p in got["pieces"]], len(got["rows"])


@pytest.mark.parametrize("mark", ["Absent", "NC"])
def test_the_header_of_the_first_page_holds_for_the_third(mark):
    marks = [[f"Nom {i}", str(8 + i % 9)] for i in range(52)]
    pages = [[["Élève", "Note"]] + marks[:26], marks[26:], [["Martin", mark], ["Paul", "12"], ["Luc", "14"], ["Eve", "9"]]]
    assert whole(pages, cols=[72, 300, 502], bold=lambda n: n == 0) == ([0, 1, 2], 57)
