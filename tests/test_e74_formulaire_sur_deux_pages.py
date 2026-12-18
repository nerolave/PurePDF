"""The same form filled on two pages (one title, one table each) holds two tables; a table that
fills its page goes on under the letterhead that every page repeats."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, tableaux
from fixtures import e74_pdfs as F


@pytest.mark.parametrize("rows, joined", [(4, False), (24, True)])
def test_the_same_words_over_the_table_of_two_pages(rows, joined):
    doc = pymupdf.open()
    for n in range(2):
        page = F.new_page(doc)
        F.write(page, 72, 110, "Bon de livraison de la Société Exemple")
        F.draw(page, [F.HEAD] + F.goods(n * rows, rows), 150)
    document.close()
    document.open_bytes(F.done(doc), name="bons.pdf")
    got = tableaux.whole(0, 1)
    assert [p["page"] for p in got["pieces"]] == ([0, 1] if joined else [0])
    assert len(got["rows"]) == (2 * rows if joined else rows) + 1
