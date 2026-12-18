"""« Feuille N » and « Folio N » are numbers of page."""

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


@pytest.mark.parametrize("line", ["Feuille {}", "Folio {}", "Inventaire, feuille {}"])
def test_the_number_of_a_sheet(line):
    pages = [[F.HEAD] + F.goods(26 * n, 26) for n in range(3)]
    got = whole(pages, lambda page, n: F.write(page, 72, 45, line.format(n + 1), 9))
    assert got == ([0, 1, 2], 79)
