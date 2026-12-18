"""A number that differs in two titles is not a number of page."""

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


@pytest.mark.parametrize("title, first", [("Tableau {}. Ventes", 1), ("Ventes de l'année {}", 2023), ("Facture n° {}", 1201)])
@pytest.mark.parametrize("rows", [6, 26])
def test_a_title_with_another_number_is_another_table(title, first, rows):
    pages = [[F.HEAD] + F.goods(n * rows, rows) for n in range(2)]
    assert joined(pages, lambda page, n: F.write(page, 72, 50, title.format(first + n))) == [0]


@pytest.mark.parametrize("line", ["Rapport annuel, page {}", "Rapport annuel {}/2", "Rapport annuel {} sur 2", "Rapport annuel | {}", "{}"])
def test_a_number_of_page_in_the_header_joins(line):
    pages = [[F.HEAD] + F.goods(n * 26, 26) for n in range(2)]
    assert joined(pages, lambda page, n: F.write(page, 72, 50, line.format(n + 1))) == [0, 1]
