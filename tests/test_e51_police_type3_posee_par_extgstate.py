"""Step 51, security pass t11: a Type3 font set by the /Font entry of an ExtGState escapes the
rule of B19; the image of its glyph stays whole in the saved file.

Defect: ISO 32000 (8.4.5, table 58) lets a graphics state set the font: ``/Font [font size]`` in
an ExtGState, applied by ``gs``, then ``Tj`` without ``Tf``. MuPDF honours it: the page shows the
glyph A of a Type3 font, whose procedure paints a grey picture of the word IMGSECRET under the
zone, and a glyph B lower down. ``_type3_fonts`` of ``app/engine/structure.py`` reads only the
/Font dictionary of each resources, never the ExtGState ones, so ``_unfiltered_picture`` does not
see the font: « Appliquer les caviardages » takes the A out of the page content, the B keeps the
font, and the procedure of A with it (the case B19 closed for a font of /Font); « Enregistrer »
succeeds, a black rectangle covers the place, and the saved file holds every sample of the image.

Expected (recipe, point 3; B19): either the pixels under the zone are gone from the saved file,
or « Appliquer » applies nothing (``OperationFailed``, the mark still pending).
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

W, H = 200, 40
ZONE = [60, 170, 290, 230]          # unrotated page, top-down: covers the glyph A and its picture
PICTURE = pymupdf.Rect(72, 180, 272, 220)


def _picture() -> bytes:
    src = pymupdf.open()
    page = src.new_page(width=W, height=H)
    page.insert_text((6, 28), "IMGSECRET", fontsize=22, fontname="helv")
    pix = page.get_pixmap(colorspace=pymupdf.csGRAY, dpi=72)
    src.close()
    assert (pix.width, pix.height) == (W, H)
    return bytes(pix.samples)


def _stream(doc: pymupdf.Document, head: str, data: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    doc.update_stream(xref, data, compress=True)
    return xref


def _obj(doc: pymupdf.Document, text: str) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, text)
    return xref


def _pdf(samples: bytes) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = _obj(doc, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    image = _stream(doc, f"<< /Type /XObject /Subtype /Image /Width {W} /Height {H} /ColorSpace /DeviceGray"
                         " /BitsPerComponent 8 >>", samples)
    proc_a = _stream(doc, "<<>>", b"200 0 d0 q 200 0 0 40 0 0 cm /Im1 Do Q")
    proc_b = _stream(doc, "<<>>", b"10 0 0 0 10 10 d1 0 0 10 10 re f")
    t3 = _obj(doc, "<< /Type /Font /Subtype /Type3 /FontBBox [0 0 200 40] /FontMatrix [1 0 0 1 0 0]"
                   f" /CharProcs << /A {proc_a} 0 R /B {proc_b} 0 R >> /Encoding << /Type /Encoding"
                   " /Differences [65 /A /B] >> /FirstChar 65 /LastChar 66 /Widths [200 10]"
                   f" /Resources << /XObject << /Im1 {image} 0 R >> >> >>")
    gs = _obj(doc, f"<< /Type /ExtGState /Font [{t3} 0 R 1] >>")
    resources = f"<< /Font << /F1 {font} 0 R >> /ExtGState << /GF {gs} 0 R >> >>"
    content = (b"BT /GF gs 72 622 Td (A) Tj ET BT /GF gs 72 100 Td (B) Tj ET"
               b" BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET")
    doc.xref_set_key(page.xref, "Resources", resources)
    doc.xref_set_key(page.xref, "Contents", f"{_stream(doc, '<<>>', content)} 0 R")
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _decompressed(doc: pymupdf.Document) -> bytes:
    out = b""
    for xref in range(1, doc.xref_length()):
        out += (doc.xref_object(xref) or "").encode("latin-1", "replace")
        if doc.xref_is_stream(xref):
            out += doc.xref_stream(xref) or b""
    return out


def test_a_type3_font_set_by_an_extgstate_under_an_applied_zone_leaves_the_file(tmp_path):
    samples = _picture()
    row = samples[W * 20 + 10: W * 20 + 150]   # a row of samples across the letters
    assert len(set(row)) > 2
    data = _pdf(samples)

    # precondition, read apart: the page shows the glyphs and the picture, the file holds its samples
    src = pymupdf.open(stream=data)
    try:
        assert "A" in src[0].get_text() and "B" in src[0].get_text()
        shown = src[0].get_pixmap(clip=PICTURE, dpi=72, colorspace=pymupdf.csGRAY)
        assert len(set(shown.samples)) > 2, "the page does not show the picture"
        assert row in _decompressed(src)
    finally:
        src.close()

    document.open_bytes(data, name="type3-gs-font.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [ZONE]}], document.info()["revision"], "draw")
    try:
        structure.apply_redactions(None, document.info()["revision"])
    except document.OperationFailed:
        assert len(structure.marks()["marks"]) == 1
        return
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        assert "KEPTWORD" in out[0].get_text()
        leaked = row in _decompressed(out)
    finally:
        out.close()
    assert not leaked, ("« Appliquer » then « Enregistrer » left the picture of the glyph A whole in the file: "
                        "the Type3 font set by an ExtGState escaped the rule of B19")
