"""Defect (security pass, tour 3 of step 04): a new text with a hyphen is refused in an Arial font.

Arial draws the hyphen (U+002D) and the soft hyphen (U+00AD) with the same glyph.
A font that PyMuPDF embeds (a replacement Arial, or an original font embedded
again from its file) gets a ``ToUnicode`` table that reads that glyph as U+00AD.
``replace`` reads the new text back (``_norm_text(text) in _norm_text(_text(p))``),
finds "Jean\\xadPierre" where "Jean-Pierre" was typed, and undoes the operation:
``operation_failed``. A date "12-03-2024", a compound name, a phone number cannot be
written in such a document, and the page shows the error of a failed operation.

Expected (recipe 5, 8 and 9; property 7 of the pass): the new text is written, and
read back as typed, hyphen included.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs


@pytest.mark.parametrize("case,word,new", [
    ("arial_full", "Facture", "Jean-Pierre"),
    ("base14", "Facture", "Łódź-Nord"),  # Ł is not in WinAnsi: the replacement Arial writes it
])
def test_a_hyphen_is_written_and_read_back_as_typed(case, word, new):
    data = e04_pdfs.CASES[case][0]()
    # Precondition, read apart: the word is on the page, the new text holds a plain hyphen.
    src = pymupdf.open("pdf", data)
    hits = [w for w in src[0].get_text("words") if w[4] == word]
    assert len(hits) == 1 and "-" in new and "\xad" not in new
    r = pymupdf.Rect(hits[0][:4])

    document.open_bytes(data, name=f"{case}.pdf")
    try:
        result = textedit.replace(0, [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]], new,
                                  document.info()["revision"])
    except document.DocumentError as exc:
        pytest.fail(f"{case}: {new!r} is refused: {exc.code} {exc.detail}")
    with document.locked() as doc:
        text = doc[0].get_text().replace("\xa0", " ")
    assert new in text, (result, text)
