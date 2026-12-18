"""Step 53, B11: the copy kept by the preview of a stamp is closed when the document closes.

Defect: the fix of B10 keeps a whole copy of the open document (decrypted when the PDF was
protected) in ``tampons._sources``; after ``document.close()`` it stayed in memory until the next
preview of another revision, or for ever. Expected: ``document.close`` (and so the opening of
another document, which closes the previous one under the lock) closes it and empties the cache.
"""

from __future__ import annotations

from app.engine import document, tampons
from fixtures import e53_pdfs as f


def _kept() -> list:
    with document._lock:  # not ``locked()``, which refuses when no document is open
        return list(tampons._sources.values())


def _preview_once() -> list:
    assert tampons.preview({"kind": "copy"}, 0)["fits"]
    kept = _kept()
    assert len(kept) == 1 and not kept[0].is_closed  # precondition: the preview keeps its copy
    return kept


def test_closing_the_document_closes_the_kept_copy():
    document.open_bytes(f.long_pdf(5), name="a.pdf")
    kept = _preview_once()
    document.close()
    assert kept[0].is_closed
    assert _kept() == []


def test_opening_another_document_closes_the_kept_copy():
    document.open_bytes(f.long_pdf(5), name="a.pdf")
    kept = _preview_once()
    document.open_bytes(f.mixed_pdf(), name="b.pdf")
    assert kept[0].is_closed
    assert _kept() == []
