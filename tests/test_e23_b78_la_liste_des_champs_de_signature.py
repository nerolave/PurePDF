"""Step 23, security pass of round 6: the list of signature fields reads the whole text of
every page that holds a signature field, outside the work budget of B75, even when the page
has no handwriting font at all.

Defect: since the fix of 08/B07 (step 23), ``overlay.other_widgets`` (``GET
/api/overlay/fields``, under the document lock, fetched again at every revision of the
document) calls ``_handwriting(page)`` for each page that holds a signature field, which
reads ``page.get_text("rawdict")``: one Python dict per letter of the page, whatever its
font, before keeping the letters of a handwriting font. The budget of B75 counts only the
boxes compared with the fields, never this read. A forged PDF of about 50 KB whose 10 pages
share one content stream drawing a form XObject 200 times (400 000 letters of Helvetica per
page, no handwriting font anywhere) and hold one signature field each is listed in several
seconds; the step began (4cc04cc) with no text read in this list at all.

Expected: the text of a page without any letter in a handwriting font does not cost the list
of signature fields its read (or that read is bounded with the budget); the 10 pages are
listed in well under 1.5 s, as the same pages without text.
"""

from __future__ import annotations

import time

import pymupdf

from app.engine import document, overlay

PAGES = 10
REPEATS = 200  # draws of the form XObject of 2 000 letters per page
BOUND = 3  # seconds: 1 to 1.2 s measured under load, 7 s on the red defect, so it keeps both apart


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged(with_text: bool) -> bytes:
    doc = pymupdf.open()
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    form = doc.get_new_xref()
    doc.update_object(form, f"<< /Type /XObject /Subtype /Form /BBox [0 0 600 842] "
                            f"/Resources << /Font << /F1 {font} 0 R >> >> >>")
    lines = [f"BT /F1 4 Tf 10 {830 - i * 4} Td ({'abcdefghij' * 10}) Tj ET" for i in range(20)]
    doc.update_stream(form, "\n".join(lines).encode("ascii"))
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, ("q /X0 Do Q\n" * (REPEATS if with_text else 0)).encode("ascii"))
    for p in range(PAGES):
        page = doc.new_page(width=600, height=842)
        doc.xref_set_key(page.xref, "Resources", f"<< /XObject << /X0 {form} 0 R >> >>")
        doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
        w.field_name = f"signature{p}"
        w.rect = pymupdf.Rect(400, 5, 500, 40)
        page.add_widget(w)
    return doc.tobytes(garbage=1, deflate=True)


def _listed(path, with_text: bool) -> float:
    document.open_path(str(path), discard=True)
    with document.locked() as doc:
        # precondition, read apart: the fields, the shared content, the letters and fonts of a page
        sigs = [w for p in doc for w in p.widgets() if w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE]
        contents = {doc.xref_get_key(p.xref, "Contents")[1] for p in doc}
        if doc.page_count != PAGES or len(sigs) != PAGES or len(contents) != 1:
            raise Precondition(f"{doc.page_count} pages, {len(sigs)} signature fields, contents {contents}")
        if with_text:
            spans = [s for b in doc[0].get_text("rawdict")["blocks"] for ln in b.get("lines", [])
                     for s in ln["spans"]]
            letters = sum(len(s["chars"]) for s in spans)
            fonts = {s["font"] for s in spans}
            keys = [f.split("+")[-1].replace(" ", "").lower() for f in fonts]
            if letters < REPEATS * 2000 or any(k.startswith(overlay._HANDWRITING_KEYS) for k in keys):
                raise Precondition(f"page 1 holds {letters} letters in {fonts}")
        t0 = time.perf_counter()
        others = overlay.other_widgets(doc)
        elapsed = time.perf_counter() - t0
    if len(others) != PAGES or any(o.get("signed") for o in others):
        raise Precondition(f"other_widgets lists {len(others)} widgets, "
                           f"{sum(bool(o.get('signed')) for o in others)} signed")
    return elapsed


def test_pages_without_handwriting_font_cost_the_signature_list_no_text_read(tmp_path):
    path = tmp_path / "signatures-texte-imprime.pdf"
    path.write_bytes(_forged(with_text=True))
    if path.stat().st_size > 100_000:
        raise Precondition(f"the forged PDF weighs {path.stat().st_size} bytes")
    elapsed = _listed(path, with_text=True)
    assert elapsed < BOUND, (f"other_widgets took {elapsed:.2f} s for {PAGES} signature fields on pages of "
                             f"{REPEATS * 2000} letters of Helvetica, no handwriting font "
                             f"({path.stat().st_size} bytes; bound {BOUND} s)")


def test_control_the_same_pages_without_text(tmp_path):
    """Control, not a defect: the same pages and fields without text are listed fast."""
    path = tmp_path / "signatures-sans-texte.pdf"
    path.write_bytes(_forged(with_text=False))
    # Control witness: the bound itself, not a third of it, so a loaded machine does not fail it.
    assert _listed(path, with_text=False) < BOUND
