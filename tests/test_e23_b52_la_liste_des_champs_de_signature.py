"""Step 23, security pass of closing: the list of signature fields extracts the whole page once per field.

Defect: ``_signed`` (``app/engine/overlay.py``, fix of 08/B07 in step 23) calls
``page.get_text("dict", clip=field)`` for every signature field. MuPDF reads the whole page for
each call, so ``other_widgets`` (``GET /api/overlay/fields``, read under the document lock each
time the form layer is drawn) costs the number of signature fields times the cost of reading the
page. A forged PDF of one page with 100 signature fields and 2000 lines of text keeps the lock
about 4.5 s on this PC, where the same call took 0.02 s before step 23 (control run on 4cc04cc).

Expected: the time of ``other_widgets`` does not multiply the cost of the page by the number of
signature fields: the PDF below is listed in well under 1.5 s (more than ten times the 0.02 to
0.08 s of the list without the reading of each field).
"""

from __future__ import annotations

import time

import pymupdf

from app.engine import document, overlay

FIELDS = 100
LINES = 2000
BOUND = 1.5  # seconds


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    tw = pymupdf.TextWriter(page.rect)
    font = pymupdf.Font("helv")
    for i in range(LINES):
        tw.append((20, 10 + (i % 160) * 5), f"line {i} some text of the form", font=font, fontsize=4)
    tw.write_text(page)
    for k in range(FIELDS):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
        w.field_name = f"sig{k}"
        x = 300 + (k % 20) * 14
        y = 20 + ((k // 20) * 14) % 800
        w.rect = pymupdf.Rect(x, y, x + 12, y + 12)
        page.add_widget(w)
    return doc.tobytes()


def test_signature_fields_are_listed_without_reading_the_page_once_per_field(tmp_path):
    path = tmp_path / "signatures.pdf"
    path.write_bytes(_forged())
    document.open_path(str(path), discard=True)
    with document.locked() as doc:
        # precondition, read apart: the fields and the text are there
        kinds = [w.field_type for w in doc[0].widgets()]
        if kinds.count(pymupdf.PDF_WIDGET_TYPE_SIGNATURE) != FIELDS:
            raise Precondition(f"{kinds.count(pymupdf.PDF_WIDGET_TYPE_SIGNATURE)} signature fields")
        if "line 1999" not in doc[0].get_text():
            raise Precondition("the text of the page is missing")
        t0 = time.perf_counter()
        others = overlay.other_widgets(doc)
        elapsed = time.perf_counter() - t0
    if len(others) != FIELDS:
        raise Precondition(f"other_widgets lists {len(others)} widgets")
    assert elapsed < BOUND, (f"other_widgets took {elapsed:.2f} s for {FIELDS} signature fields "
                             f"on a page of {LINES} lines (bound {BOUND} s)")
