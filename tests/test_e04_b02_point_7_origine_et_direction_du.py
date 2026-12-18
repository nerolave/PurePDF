"""B02: recipe point 7 checked against the PDF itself, not against the engine.

The old test compared the new text to what ``textedit.locate`` said of the old
one: a wrong origin in the engine passed on both sides. Here the span of the old
word is read by PyMuPDF on the built PDF, before any correction and without
``textedit``; after the correction, the span of the new text must match it:
origin within 0.5 pt, size within 0.1 pt, exact colour, same direction, rotated
page included.
"""

from __future__ import annotations

import math

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs

NEW = "Avoir"


def _first_char(page: pymupdf.Page, rect: pymupdf.Rect, text: str) -> dict:
    """The first character (in writing order) of ``text`` written inside ``rect``,
    with the size, colour and direction of its span and line."""
    hits = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                chars = span["chars"]
                spelled = "".join(ch["c"] for ch in chars)
                start = spelled.find(text)
                while start >= 0:
                    ch = chars[start]
                    box = pymupdf.Rect(ch["bbox"])
                    if rect.contains((box.tl + box.br) / 2):
                        hits.append({"origin": tuple(ch["origin"]), "size": span["size"],
                                     "color": span["color"], "dir": tuple(line["dir"])})
                    start = spelled.find(text, start + 1)
    assert len(hits) == 1, (text, hits)
    return hits[0]


@pytest.mark.parametrize("name", list(e04_pdfs.CASES))
def test_new_text_has_the_origin_size_colour_and_direction_of_the_old_one(name):
    build, word, page_no = e04_pdfs.CASES[name]
    data = build()
    src = pymupdf.open("pdf", data)
    page = src[page_no]
    rect = pymupdf.Rect(next(w for w in page.get_text("words") if w[4] == word)[:4])
    old = _first_char(page, rect, word)
    src.close()

    document.open_bytes(data, name=f"{name}.pdf")
    result = textedit.replace(page_no, [[(rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2]], NEW,
                              document.info()["revision"])
    assert result["reduced"] is False
    with document.locked() as doc:
        page = doc[page_no]
        written = pymupdf.Rect(next(w for w in page.get_text("words") if w[4] == NEW)[:4])
        new = _first_char(page, written, NEW)
    assert math.dist(new["origin"], old["origin"]) <= 0.5, (new["origin"], old["origin"])
    assert abs(new["size"] - old["size"]) <= 0.1
    assert new["color"] == old["color"]
    assert all(abs(a - b) < 1e-3 for a, b in zip(new["dir"], old["dir"])), (new["dir"], old["dir"])
