"""Step 51, B11: « Appliquer » fails on a text whose marked content carries an /ActualText
different from the visible text.

Defect: the page draws ZORGLUB inside ``/Span <</MCID 0 /ActualText (AUTRECHOSE)>> BDC``. A
mark posed over ZORGLUB, then ``structure.apply_redactions``, raises ``OperationFailed``
(RuntimeError « the rest of the line cannot be found after the redaction », from
``app/engine/textedit.py``); the document is restored and nothing is applied.

Expected: the redaction applies; once saved, neither the visible word nor its /ActualText is
anywhere in the file, and the text outside the zone stays. Reported by the lead on
2026-11-29 to step 55 (textedit.py is outside step 51): kept as a strict xfail.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure
from fixtures import e51_pdfs as F


@pytest.fixture(autouse=True)
def closed():
    yield
    document.close()


def _streams(doc: pymupdf.Document) -> bytes:
    out = b""
    for xref in range(1, doc.xref_length()):
        if doc.xref_is_stream(xref):
            out += doc.xref_stream(xref) or b""
    return out


def test_a_word_with_another_actualtext_is_redacted_and_saved_without_it(tmp_path):
    data = F.actualtext_mismatch()
    before = pymupdf.open("pdf", data)
    assert F.VISIBLE.encode() in _streams(before) and F.ACTUAL in before[0].get_text()
    document.open_bytes(data, name="actualtext.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [list(F.VISIBLE_RECT)]}], document.info()["revision"])
    try:
        structure.apply_redactions(None, document.info()["revision"])
    except document.OperationFailed as exc:
        # Only the known B11 failure counts as the expected one: any other engine failure fails.
        if "the rest of the line cannot be found" not in str(exc.__cause__ or exc):
            pytest.fail(f"another failure than B11: {exc!r} ({exc.__cause__!r})")
        raise
    out = tmp_path / "masque.pdf"
    document.save(str(out))
    saved = pymupdf.open(out)
    raw = _streams(saved)
    text = saved[0].get_text()
    assert F.VISIBLE.encode() not in raw and F.VISIBLE not in text
    assert F.ACTUAL.encode() not in raw and F.ACTUAL not in text
    assert F.KEPT in text
    assert not list(saved[0].annots(types=[pymupdf.PDF_ANNOT_REDACT]))
