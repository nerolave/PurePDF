"""Defect (security pass of tour 5, step 04): the word that follows a reduced correction
can no longer be corrected.

A first correction writes a text wider than the old word: it is reduced to fit the
room up to the next word (recipe point 10), so it ends where that word starts. A
second correction of that next word then ends in ``operation_failed``
("neighbour word ... changed"): the new text, written right after the first
correction, is read in the same word as it, and the neighbour check takes the
first correction for a changed neighbour. The document is restored, but the word
cannot be corrected (the same code at e9fa96e, before the tours 4 and 5).

Expected (recipe point 5): validating the new text replaces the selection; the
first correction stays as written.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs


def _centre(word: str) -> list:
    with document.locked() as doc:
        hits = [w for w in doc[0].get_text("words") if w[4] == word]
    assert len(hits) == 1, (word, hits)
    r = pymupdf.Rect(hits[0][:4])
    return [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]]


@pytest.mark.parametrize("case, first, wider, second, new", [
    ("base14", "Objet", "Jeanpierre", "Facture", "EUR"),
    ("amount", "234,56", "Jeanpierr", "€", "$"),
])
def test_word_after_a_reduced_correction_is_corrected(case, first, wider, second, new):
    document.open_bytes(e04_pdfs.CASES[case][0](), name=f"{case}.pdf", discard=True)
    res = textedit.replace(0, _centre(first), wider, document.info()["revision"])
    # precondition, read apart: the first correction was reduced to fit the room
    assert res["reduced"], res
    point = _centre(second)

    try:
        textedit.replace(0, point, new, document.info()["revision"])
    except document.DocumentError as exc:
        pytest.fail(f"{case}: correction of {second!r} refused: {exc.code} {exc.__cause__ or exc.detail}")
    with document.locked() as doc:
        text = doc[0].get_text()
    assert new in text and wider in text, text
