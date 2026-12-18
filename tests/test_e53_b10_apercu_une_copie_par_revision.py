"""Step 53, B10: the preview of a stamp serialises the open document once per revision, not at
each preview.

Defect: the fix of B09 made ``tampons.preview`` call ``document.copy_of(d)`` (the whole document
serialised then read again) under ``document.locked()`` at every preview; on a heavy document
every key typed in the stamps window held the lock for seconds and the thumbnails, the page
rendering and every other route waited. Expected: one copy per revision, kept while the revision
stays, closed when it changes; each preview copies its page from that copy into a one-page
document it draws on, so the kept copy never carries a stamp of a preview, and the open document
is never touched (B09).
"""

from __future__ import annotations

import pymupdf

from app.engine import document, pages, tampons
from fixtures import e53_pdfs as f


def _count_copies(monkeypatch) -> list[int]:
    calls: list[int] = []
    real = document.copy_of

    def counted(doc):
        calls.append(1)
        return real(doc)

    monkeypatch.setattr(document, "copy_of", counted)
    return calls


def _drawn_texts(monkeypatch) -> list[str]:
    """The text of each working page right after the preview drew its stamp on it."""
    texts: list[str] = []
    real = tampons._draw

    def recorded(page, plan, stream, font_xref):
        real(page, plan, stream, font_xref)
        texts.append(page.get_text())

    monkeypatch.setattr(tampons, "_draw", recorded)
    return texts


def _size(shown: dict) -> tuple[int, int]:
    pix = pymupdf.Pixmap(shown["png"])
    return pix.width, pix.height


def _text(word: str) -> dict:
    return {"kind": "text", "text": word, "place": "top-left", "margin": 30, "size": 20}


def test_two_previews_on_one_revision_serialise_the_document_once(monkeypatch):
    document.open_bytes(f.long_pdf(), name="long.pdf")
    calls = _count_copies(monkeypatch)
    assert tampons.preview(_text("ALPHA"), 3)["fits"]
    assert tampons.preview(_text("BRAVO"), 7)["fits"]
    assert len(calls) == 1


def test_a_change_and_its_undo_show_in_the_next_preview(monkeypatch):
    document.open_bytes(f.long_pdf(12), name="long.pdf")
    texts = _drawn_texts(monkeypatch)
    w, h = _size(tampons.preview(_text("ALPHA"), 0))
    assert w < h  # precondition: an A4 page upright
    pages.rotate([0], 90)
    assert _size(tampons.preview(_text("ALPHA"), 0)) == (h, w)
    document.undo()
    assert _size(tampons.preview(_text("ALPHA"), 0)) == (w, h)
    tampons.stamp({"kind": "text", "text": "TAMPONPOSE"}, [0])
    texts.clear()
    tampons.preview(_text("BRAVO"), 0)
    assert "TAMPONPOSE" in texts[-1] and "BRAVO" in texts[-1]
    document.undo()
    tampons.preview(_text("CHARLIE"), 0)
    assert "TAMPONPOSE" not in texts[-1] and "CHARLIE" in texts[-1]


def test_the_first_preview_after_another_document_shows_that_document(monkeypatch):
    texts = _drawn_texts(monkeypatch)
    document.open_bytes(f.long_pdf(5), name="a.pdf")
    tampons.preview(_text("ALPHA"), 0)
    assert "Feuille 1" in texts[-1]
    document.open_bytes(f.mixed_pdf(), name="b.pdf")
    with document.locked() as d:
        own = d[0].get_text().strip()
    assert own  # precondition: the first page of the second document carries a text of its own
    assert tampons.preview(_text("BRAVO"), 0)["fits"]
    assert "Feuille" not in texts[-1] and own.splitlines()[0] in texts[-1]


def test_a_preview_leaves_no_trace_in_the_kept_copy(monkeypatch):
    document.open_bytes(f.long_pdf(5), name="long.pdf")
    texts = _drawn_texts(monkeypatch)
    tampons.preview(_text("ALPHA"), 2)
    tampons.preview(_text("BRAVO"), 2)
    assert "BRAVO" in texts[-1] and "ALPHA" not in texts[-1]
    with document.locked():
        kept = list(tampons._sources.values())
    assert len(kept) == 1
    words = kept[0][2].get_text()
    assert "Feuille 3" in words and "ALPHA" not in words and "BRAVO" not in words
