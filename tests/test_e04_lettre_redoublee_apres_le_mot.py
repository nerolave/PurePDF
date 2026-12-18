"""Defect (security pass of tour 7, step 04): a word followed on its line by a doubled
letter is refused when that letter's advance equals the advance of the first letter of
the word ("150" in "Montant 150 000 euros", "1" in "Total HT 1 000,00 €").

The digits of Helvetica and Arial all have the same advance (0.556 em), so do all the
letters of Courier. Erasing "150", which follows kept characters of the same string,
makes MuPDF move the rest of the line back by the advance of "1" (the mechanism of B01).
The second "0" of "000" then lands exactly on the old place of the first "0".
``_moved`` (tour 7) pairs a letter read at an old place of the same letter as a letter
that kept its place: the first "0" is taken for unmoved, the letters away are paired
with the wrong old places, the shift read is three advances instead of one (two in
Courier), no gap of the stream puts it back, and the correction is refused ("the rest
of the line moved by 20.02 pt and could not be put back", 14.40 pt in Courier,
operation_failed 422), with no effect. The engine of d3bc099 corrected each of these
words.

Expected (recipe points 5, 6 and 12): validating the new text replaces the word; the
other words of the line keep their text and their rectangle.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs


def _line(text: str, font: str = "helv", fontfile: str | None = None) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    if fontfile:
        page.insert_font(fontname="F0", fontfile=fontfile)
        font = "F0"
    page.insert_text((72, 150), text, fontsize=12, fontname=font)
    return doc.tobytes(garbage=3, deflate=True)


def _words() -> list:
    with document.locked() as doc:
        return [(w[4], pymupdf.Rect(w[:4])) for w in doc[0].get_text("words")]


@pytest.mark.parametrize("line, font, fontfile, word, new, doubled", [
    pytest.param("Montant 150 000 euros", "helv", None, "150", "250", "000", id="helvetica-150-000"),
    pytest.param("Total HT 1 000,00 €", None, e04_pdfs.ARIAL, "1", "2", "000,00", id="arial-1-000"),
    pytest.param("Code abc dd ee", "cour", None, "abc", "xyz", "dd", id="courier-abc-dd"),
])
def test_word_followed_by_a_doubled_letter_is_corrected(line, font, fontfile, word, new, doubled):
    document.open_bytes(_line(line, font, fontfile), name="doubled.pdf", discard=True)
    before = _words()
    # precondition, read apart: the word and the word with the doubled letter are on the
    # line, and the first letter of the word advances as much as the doubled letter
    texts = [t for t, _r in before]
    assert word in texts and doubled in texts, texts
    with document.locked() as doc:
        span = next(s for b in doc[0].get_text("dict")["blocks"] for l in b.get("lines", [])
                    for s in l["spans"])
        fontname = span["font"]
    metrics = pymupdf.Font(fontfile=fontfile) if fontfile else pymupdf.Font(font)
    pair = next(c for c, c2 in zip(doubled, doubled[1:]) if c == c2)
    assert abs(metrics.glyph_advance(ord(word[0])) - metrics.glyph_advance(ord(pair))) < 1e-6, fontname

    r = next(r for t, r in before if t == word)
    try:
        textedit.replace(0, [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]], new, document.info()["revision"])
    except document.DocumentError as exc:
        pytest.fail(f"correction of {word!r} in {line!r} refused: {exc.code} {exc.__cause__ or exc.detail}")
    after = _words()
    assert new in [t for t, _r in after], after
    for t, rect in before:
        if t == word:
            continue
        assert any(t == t2 and all(abs(a - b) <= 0.1 for a, b in zip(rect, r2)) for t2, r2 in after), (t, after)
