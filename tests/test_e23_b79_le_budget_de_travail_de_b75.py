"""Step 23, security pass of round 6: the work budget of B75 starts again at every page, so
the list of signature fields of a document costs pages x budget.

Defect: ``overlay.other_widgets`` (``GET /api/overlay/fields``, under the document lock,
fetched again at every revision) gives each page its own ``_SIGNED_BUDGET`` of 2 million
comparisons (``budget = [_SIGNED_BUDGET]`` when the first signature field of a page is met).
Pages may share one content stream: a forged PDF whose 20 pages share one band of 32 000
handwriting letters (font named ``SegoeScript``) and hold 70 thin signature fields each spends
the whole budget on every page, and the list takes about 20 times the budget of one page.

Expected: the budget bounds the work of the list whatever the layout, pages included: with
the budget spent, the list costs no more than what it reads anyway (the same document listed
with no budget at all, every field judged by /V, here ``_SIGNED_BUDGET = 0``) plus about one
budget; well under that floor plus 1 s.
"""

from __future__ import annotations

import time

import pymupdf

from app.engine import document, overlay

PAGES = 20
FIELDS = 70
LINES, LETTERS = 160, 200
MARGIN = 1.0  # seconds over the floor; one budget is about 0.3 s


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged() -> bytes:
    doc = pymupdf.open()
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /SegoeScript /Encoding /WinAnsiEncoding >>")
    word = ("abcdefghij" * (LETTERS // 10))[:LETTERS]
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, "\n".join(f"BT /F1 2.5 Tf 10 400 Td ({word}) Tj ET"
                                         for _ in range(LINES)).encode("ascii"))
    for p in range(PAGES):
        page = doc.new_page(width=600, height=842)
        doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
        doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
        for k in range(FIELDS):
            x = 330 + k * 0.6 + 0.13
            w = pymupdf.Widget()
            w.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
            w.field_name = f"s{p}_{k}"
            w.rect = pymupdf.Rect(x, 5, x + 0.3, 835)
            page.add_widget(w)
    return doc.tobytes(garbage=1, deflate=True)


def _timed(doc) -> float:
    t0 = time.perf_counter()
    others = overlay.other_widgets(doc)
    elapsed = time.perf_counter() - t0
    if len(others) != PAGES * FIELDS or any(o.get("signed") for o in others):
        raise Precondition(f"other_widgets lists {len(others)} widgets, "
                           f"{sum(bool(o.get('signed')) for o in others)} signed")
    return elapsed


def test_the_budget_bounds_the_list_of_a_document_not_of_each_page(tmp_path, monkeypatch):
    path = tmp_path / "signatures-pages.pdf"
    path.write_bytes(_forged())
    document.open_path(str(path), discard=True)
    with document.locked() as doc:
        # precondition, read apart: shared content, letters of one page, fields left of none
        contents = {doc.xref_get_key(p.xref, "Contents")[1] for p in doc}
        spans = [s for b in doc[0].get_text("rawdict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]]
        boxes = [c["bbox"] for s in spans if s["font"] == "SegoeScript" for c in s["chars"]]
        if len(contents) != 1 or len(boxes) != LINES * LETTERS or max(b[2] for b in boxes) >= 330:
            raise Precondition(f"contents {contents}, {len(boxes)} handwriting letters")
        if FIELDS * LINES * LETTERS <= overlay._SIGNED_BUDGET:
            raise Precondition("the fields of one page do not spend the budget of the page")
        monkeypatch.setattr(overlay, "_SIGNED_BUDGET", 0)
        floor = _timed(doc)  # what the list reads anyway, every field judged by /V
        monkeypatch.undo()
        elapsed = _timed(doc)
    assert elapsed < floor + MARGIN, (f"other_widgets took {elapsed:.2f} s for {PAGES} pages of {FIELDS} "
                                      f"signature fields over one shared band of {LINES * LETTERS} handwriting "
                                      f"letters, against {floor:.2f} s with no budget (margin {MARGIN} s)")
