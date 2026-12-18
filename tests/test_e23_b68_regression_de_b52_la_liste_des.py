"""Step 23, security pass of round 3: régression de B52, the list of signature fields still
costs the number of fields times the text of the page when that text is in a handwriting font.

Defect: the fix of B52 (round 3) reads the page once (``overlay._handwriting``), then
``_signed`` walks, for every signature field, every letter of every handwriting span whose
box touches the field (``kept = [c for c in chars if _touch(c, zone)]``). A forged PDF of
one page, 1000 thin signature fields crossing 160 lines of 200 letters in a font named
``SegoeScript`` (a span touching a field but not half inside it never stops the walk), keeps
the document lock of ``GET /api/overlay/fields`` about six seconds on this PC
(``other_widgets``: 400 fields 2.3 s, 200 fields 0.9 s, linear in fields times letters).

Expected, as for B52: the time of ``other_widgets`` does not multiply the text of the page
by the number of signature fields; the PDF below is listed in well under 2.5 s.
"""

from __future__ import annotations

import time

import pymupdf

from app.engine import document, overlay

FIELDS = 1000
LINES = 160
LETTERS = 200
BOUND = 2.5  # seconds; measured (B82 of step 25): 0.74 s alone, 1.88 s under load (eight
# lists at once), 3.0 s alone and 8.9 s under load with the walk per field of the defect


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /SegoeScript "
                            "/Encoding /WinAnsiEncoding >>")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    word = ("abcdefghij" * (LETTERS // 10))[:LETTERS]
    ops = [f"BT /F1 5 Tf 10 {830 - i * 5} Td ({word}) Tj ET" for i in range(LINES)]
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, "\n".join(ops).encode("ascii"))
    doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
    for k in range(FIELDS):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
        w.field_name = f"sig{k}"
        x = 40 + (k % 400) * 0.6 + 0.13
        w.rect = pymupdf.Rect(x, 5, x + 0.3, 835)
        page.add_widget(w)
    return doc.tobytes()


def test_signature_fields_over_handwriting_text_are_listed_without_walking_it_per_field(tmp_path):
    path = tmp_path / "signatures-manuscrites.pdf"
    path.write_bytes(_forged())
    document.open_path(str(path), discard=True)
    with document.locked() as doc:
        # precondition, read apart: the fields and the handwriting text are there
        page = doc[0]
        kinds = [w.field_type for w in page.widgets()]
        fonts = {s["font"] for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])
                 for s in ln["spans"]}
        letters = sum(len(s["text"]) for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])
                      for s in ln["spans"])
        if kinds.count(pymupdf.PDF_WIDGET_TYPE_SIGNATURE) != FIELDS:
            raise Precondition(f"{kinds.count(pymupdf.PDF_WIDGET_TYPE_SIGNATURE)} signature fields")
        if fonts != {"SegoeScript"} or letters != LINES * LETTERS:
            raise Precondition(f"text of the page: fonts {fonts}, {letters} letters")
        t0 = time.perf_counter()
        others = overlay.other_widgets(doc)
        elapsed = time.perf_counter() - t0
    if len(others) != FIELDS:
        raise Precondition(f"other_widgets lists {len(others)} widgets")
    assert elapsed < BOUND, (f"other_widgets took {elapsed:.2f} s for {FIELDS} signature fields "
                             f"over {LINES * LETTERS} handwriting letters (bound {BOUND} s)")
