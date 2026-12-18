"""Defect B31 of step 25 (04/B29): a text condensed by Tz is retyped smaller and half as tall.

On « Objet Facture du mois » in Helvetica 12 under ``50 Tz``, the size read was 8.49 (the
expansion of the text matrix, square root of 0.5 times 12 squared), and the correction
wrote at ``100 Tz``: « Objet » retyped as it was came out wider, so reduced to 5.99, its box
16.49 pt tall became 8.23 pt.

Expected: the size of the font (12) is read and the horizontal scaling kept, so a word
retyped as it was takes its own place again (same box, not reduced), and a new word is
condensed as the old one. A text at 100 % is unchanged.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e25_m1_pdfs

HELV = pymupdf.Font("helv")


def _word(text: str):
    with document.locked() as doc:
        page = doc[0]
        hits = [pymupdf.Rect(w[:4]) for w in page.get_text("words") if w[4] == text]
    assert len(hits) == 1, hits
    return hits[0]


def _close(a, b, tol=0.15) -> bool:
    return all(abs(p - q) <= tol for p, q in zip(a, b))


@pytest.mark.parametrize("rotation", [0, 90])
@pytest.mark.parametrize("tz", [50, 150, 100])
@pytest.mark.parametrize("word", ["Objet", "Facture", "mois"])
def test_a_word_retyped_as_it_was_takes_its_own_place(word, tz, rotation):
    document.open_bytes(e25_m1_pdfs.condensed_pdf(tz, rotation), name="tz.pdf")
    before = _word(word)
    point = [(before.x0 + before.x1) / 2, (before.y0 + before.y1) / 2]
    found = textedit.locate(0, [point])
    assert found["size"] == 12.0, found
    result = textedit.replace(0, [point], word, document.info()["revision"])
    assert (result["size"], result["reduced"]) == (12.0, False), result
    after = _word(word)
    assert _close(before, after), (before, after)


@pytest.mark.parametrize("tz", [50, 150])
def test_a_new_word_is_condensed_as_the_old_one(tz):
    document.open_bytes(e25_m1_pdfs.condensed_pdf(tz), name="tz.pdf")
    before = _word("Facture")
    point = [(before.x0 + before.x1) / 2, (before.y0 + before.y1) / 2]
    textedit.replace(0, [point], "Avoir", document.info()["revision"])
    after = _word("Avoir")
    assert abs(after.width - HELV.text_length("Avoir", 12) * tz / 100) <= 0.15, after
    assert abs(after.height - before.height) <= 0.15, (before, after)
