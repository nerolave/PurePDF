"""A word or a dash at the top of a column of figures is data under a bold header."""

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


@pytest.mark.parametrize("mark", ["Absent", "-", "NC"])
def test_a_page_that_starts_by_a_word_among_figures(mark):
    first = [["Élève", "Note"]] + [[f"Nom {chr(65 + i)}", str(8 + i % 9)] for i in range(26)]
    then = [["Martin", mark], ["Paul", "12"], ["Luc", "14"], ["Eve", "9"]]
    doc = pymupdf.open()
    F.draw(F.new_page(doc), first, 100, cols=[72, 300, 502], bold_head=True)
    F.draw(F.new_page(doc), then, 100, cols=[72, 300, 502])
    document.close()
    document.open_bytes(F.done(doc), name="x.pdf")
    got = tableaux.whole(0, 1)
    assert [p["page"] for p in got["pieces"]] == [0, 1] and len(got["rows"]) == 31
