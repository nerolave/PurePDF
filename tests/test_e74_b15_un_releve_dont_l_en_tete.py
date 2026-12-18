"""A statement whose letterhead holds its number of page, under the top margin, is one table."""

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


@pytest.mark.parametrize("line", ["Page {}/3", "Relevé de compte, page {}"])
def test_the_number_of_page_of_a_letterhead(line):
    def letterhead(page, n):
        F.write(page, 72, 40, "Banque Exemple")
        F.write(page, 72, 90, line.format(n + 1))

    pages = [[F.HEAD] + F.goods(n * 26, 26 if n < 2 else 5) for n in range(3)]
    assert joined(pages, letterhead, top=120) == [0, 1, 2]
