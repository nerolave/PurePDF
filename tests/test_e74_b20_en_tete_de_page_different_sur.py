"""A header of page that changes from odd to even pages does not cut the table."""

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


@pytest.mark.parametrize("count", [4, 5])  # on 3 pages, the header of the second is seen once: a title as well
def test_the_headers_of_odd_and_even_pages(count):
    pages = [[F.HEAD] + F.goods(26 * n, 26) for n in range(count)]
    names = ["Rapport annuel de la société", "Chapitre des stocks"]
    got = whole(pages, lambda page, n: F.write(page, 72, 45, names[n % 2], 9))
    assert got == (list(range(count)), 26 * count + 1)
