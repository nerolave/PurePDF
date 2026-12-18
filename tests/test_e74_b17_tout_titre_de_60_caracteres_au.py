"""« suite à » in a title does not say the rest of a table."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, tableaux
from fixtures import e74_pdfs as F


def joined(pages, deco=None, top=100, **kw):
    """The pages that the whole first table covers."""
    doc = pymupdf.open()
    for n, rows in enumerate(pages):
        page = F.new_page(doc)
        if deco:
            deco(page, n)
        F.draw(page, rows, top, bold_head=True, **kw)
    document.close()
    document.open_bytes(F.done(doc), name="x.pdf")
    return [p["page"] for p in tableaux.whole(0, 1)["pieces"]]


@pytest.mark.parametrize("title, pages", [
    ("Achats décidés suite à la réunion", [0]), ("Suite aux travaux, achats", [0]),
    ("Tableau 2 (suite)", [0, 1]), ("Suite du tableau 2", [0, 1]), ("Achats, suite", [0, 1]), ("Tableau 2 (suite et fin)", [0, 1])])
def test_the_word_suite(title, pages):
    rows = [[F.HEAD] + F.goods(n * 6, 6) for n in range(2)]
    assert joined(rows, lambda page, n: n and F.write(page, 72, 85, title)) == pages
