"""Defect (security pass of tour 6, step 04): a word in the middle of a line can no longer
be corrected once the word after it has been corrected (or emptied).

The line "Objet Facture du mois" is one string of the content stream. The user corrects
"du" first (its new text goes to a content stream of its own), then "Facture". Erasing
"Facture", which follows kept characters of the same string, makes MuPDF move the rest
of that string back (the mechanism of B01). ``erase`` measures that move on the first
letter after the erased word along the baseline, which is now the first letter of the
earlier correction, written elsewhere and not moved: the move is read as zero and not
put back, "mois" stays moved, and the neighbour check refuses the correction
("neighbour word 'mois' changed", operation_failed 422). Same on the amount: "234,56"
then "1" ("neighbour word '€' changed"). Present since the fix of B01 (54f1e0b).

Expected (recipe points 5 and 12): validating the new text replaces the selection; the
other words of the page keep their text and rectangle; the earlier correction stays.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs


def _rect(word: str) -> pymupdf.Rect:
    with document.locked() as doc:
        hits = [w for w in doc[0].get_text("words") if w[4] == word]
    assert len(hits) == 1, (word, hits)
    return pymupdf.Rect(hits[0][:4])


def _centre(word: str) -> list:
    r = _rect(word)
    return [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]]


@pytest.mark.parametrize("case, right, right_new, word, new, witness", [
    ("base14", "du", "au", "Facture", "EUR", "mois"),
    ("base14", "du", "", "Facture", "EUR", "mois"),
    ("amount", "234,56", "250,00", "1", "2", "€"),
])
def test_middle_word_corrected_after_its_right_neighbour(case, right, right_new, word, new, witness):
    document.open_bytes(e04_pdfs.CASES[case][0](), name=f"{case}.pdf", discard=True)
    witness_rect = _rect(witness)
    textedit.replace(0, _centre(right), right_new, document.info()["revision"])
    # precondition, read apart: the first correction is done, the word and the witness
    # further right on the line are where they were
    with document.locked() as doc:
        text = doc[0].get_text()
    assert right not in text.split() and (not right_new or right_new in text.split()), text
    assert all(abs(a - b) <= 0.1 for a, b in zip(_rect(witness), witness_rect))
    point = _centre(word)

    try:
        textedit.replace(0, point, new, document.info()["revision"])
    except document.DocumentError as exc:
        pytest.fail(f"{case}: correction of {word!r} after {right!r} refused: "
                    f"{exc.code} {exc.__cause__ or exc.detail}")
    with document.locked() as doc:
        words = doc[0].get_text("words")
    assert new in [w[4] for w in words], words
    assert all(abs(a - b) <= 0.1 for a, b in zip(_rect(witness), witness_rect))
