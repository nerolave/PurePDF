"""Step 51, security pass t9 of the closing: an image painted by a tiling pattern or by a soft
mask group under an applied zone keeps every pixel in the saved file.

Defect: a page paints an image (here a grey picture of the word IMGSECRET) through a tiling
pattern (the image is drawn by the pattern cell) or through the luminosity soft mask of an
ExtGState (the image is drawn in the /G group of the mask); the page shows the word. A zone
drawn by « Zone à masquer » over the whole picture, « Appliquer les caviardages », then
« Enregistrer »: the application succeeds, a black rectangle covers the place, and the saved
file still holds the image object with all its original samples (203 grey levels, the word
readable once the image is extracted). ``textedit.erase`` (``page.apply_redactions`` of
MuPDF) blanks the pixels of the images the page content and its Form XObjects paint, never
those of a pattern cell nor of a soft mask group; the check of B14 (``_still_readable``) looks
at characters only. The same for the glyph procedure of a Type3 font, which MuPDF does not
filter either (step 51, t10): a glyph A that paints the picture is taken under the zone, but
a glyph B of the same font kept lower down keeps the font, and the procedure of A with it
(``type3_shared``); a glyph drawn by ``d0`` paints out of its box, so an A far below the zone,
which the redaction keeps, paints the picture under it (``type3_offset``).

Expected (recipe, point 3; property 1 of the pass; the issue chosen for B14 when the engine
cannot filter the cell or the group): either the pixels under the zone are gone from the
saved file, or « Appliquer » applies nothing (``OperationFailed``, the mark still pending),
never a black rectangle over an image still whole in the file.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

W, H = 200, 40
ZONE = [60, 170, 290, 230]          # unrotated page, top-down: covers the whole picture
PICTURE = pymupdf.Rect(72, 180, 272, 220)


def _picture() -> bytes:
    """Grey samples (W x H, 8 bits) of the word IMGSECRET, drawn by the test."""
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


def _pdf(variant: str, samples: bytes) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    image = _stream(doc, f"<< /Type /XObject /Subtype /Image /Width {W} /Height {H} /ColorSpace /DeviceGray"
                         " /BitsPerComponent 8 >>", samples)
    kept = b" BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET"
    if variant.startswith("type3"):
        # the glyph A of a Type3 font paints the picture (d0: no clip, so it may paint out of its box)
        lift = 0 if variant == "type3_shared" else 300
        proc_a = _stream(doc, "<<>>", f"200 0 d0 q 200 0 0 40 0 {lift} cm /Im1 Do Q".encode())
        proc_b = _stream(doc, "<<>>", b"10 0 0 0 10 10 d1 0 0 10 10 re f")
        t3 = doc.get_new_xref()
        doc.update_object(t3, "<< /Type /Font /Subtype /Type3 /FontBBox [0 0 200 40] /FontMatrix [1 0 0 1 0 0]"
                              f" /CharProcs << /A {proc_a} 0 R /B {proc_b} 0 R >> /Encoding << /Type /Encoding"
                              " /Differences [65 /A /B] >> /FirstChar 65 /LastChar 66 /Widths [200 10]"
                              f" /Resources << /XObject << /Im1 {image} 0 R >> >> >>")
        resources = f"<< /Font << /F1 {font} 0 R /T3 {t3} 0 R >> >>"
        if variant == "type3_shared":
            # the A under the zone is taken, the B lower down keeps the font, and the procedure of A with it
            content = b"BT /T3 1 Tf 72 622 Td (A) Tj ET BT /T3 1 Tf 72 100 Td (B) Tj ET" + kept
        else:
            # the A sits far below the zone (its box untouched), its glyph paints the picture under it
            content = b"BT /T3 1 Tf 72 322 Td (A) Tj ET" + kept
    elif variant == "pattern":
        cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 200 40]"
                            " /XStep 200 /YStep 40 /Matrix [1 0 0 1 72 622]"
                            f" /Resources << /XObject << /Im1 {image} 0 R >> >> >>",
                       b"q 200 0 0 40 0 0 cm /Im1 Do Q")
        resources = f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {cell} 0 R >> >>"
        content = b"q /Pattern cs /P1 scn 72 622 200 40 re f Q" + kept
    else:
        group = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Group << /S /Transparency"
                             f" /CS /DeviceGray >> /Resources << /XObject << /Im1 {image} 0 R >> >> >>",
                        b"q 200 0 0 40 72 622 cm /Im1 Do Q")
        gs = doc.get_new_xref()
        doc.update_object(gs, f"<< /Type /ExtGState /SMask << /Type /Mask /S /Luminosity /G {group} 0 R >> >>")
        resources = f"<< /Font << /F1 {font} 0 R >> /ExtGState << /GS1 {gs} 0 R >> >>"
        content = b"q /GS1 gs 0 0 1 rg 72 622 200 40 re f Q" + kept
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


@pytest.mark.parametrize("variant", ("pattern", "softmask", "type3_shared", "type3_offset"))
def test_an_image_of_a_pattern_or_of_a_soft_mask_under_an_applied_zone_leaves_the_file(variant, tmp_path):
    samples = _picture()
    row = samples[W * 20 + 10: W * 20 + 150]   # a row of samples across the letters
    assert len(set(row)) > 2
    data = _pdf(variant, samples)

    # precondition, read apart: the page shows the picture under the zone, and the file holds its samples
    src = pymupdf.open(stream=data)
    try:
        shown = src[0].get_pixmap(clip=PICTURE, dpi=72, colorspace=pymupdf.csGRAY)
        assert len(set(shown.samples)) > 2, f"the page does not show the picture ({variant})"
        assert row in _decompressed(src)
    finally:
        src.close()

    document.open_bytes(data, name=f"{variant}.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [ZONE]}], document.info()["revision"], "draw")
    try:
        structure.apply_redactions(None, document.info()["revision"])
    except document.OperationFailed:
        # applying nothing is an honest issue (B14): the mark must then still be pending
        assert len(structure.marks()["marks"]) == 1
        return
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        assert "KEPTWORD" in out[0].get_text()
        leaked = row in _decompressed(out)
        images = [x for x in range(1, out.xref_length()) if out.xref_get_key(x, "Subtype")[1] == "/Image"]
        levels = [len(set(pymupdf.Pixmap(out, x).samples)) for x in images]
    finally:
        out.close()
    assert not leaked, (
        f"« Appliquer » then « Enregistrer » left the picture under the zone whole in the file ({variant}): "
        f"images {images}, grey levels {levels}")
