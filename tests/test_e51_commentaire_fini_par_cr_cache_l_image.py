"""Step 51, security pass t11: a comment ended by a carriage return hides, from the rule of B19,
the image a pattern cell or a soft mask group paints; the image stays whole in the saved file.

Defect: the content of a tiling pattern cell (or of the /G group of a soft mask) reads
``q 200 0 0 40 0 0 cm %c<CR>/Im1 Do Q``: a comment ended by a lone carriage return (the line end
of old Mac PDFs), then the ``Do`` of an image (a grey picture of the word IMGSECRET). MuPDF ends
a comment at CR as at LF (ISO 32000 7.2.4) and paints the image: the page shows it. The rule of
B19 (``_unfiltered_picture`` and ``_paints_picture`` of ``app/engine/structure.py``) reads the
content with ``_pdf_tokens``, which ends a comment at LF only, so it never sees the ``Do``: a zone
over the picture, « Appliquer les caviardages » then « Enregistrer » succeed, a black rectangle
covers the place, and the saved file holds every sample of the image.

Expected (recipe, point 3; B19): either the pixels under the zone are gone from the saved file,
or « Appliquer » applies nothing (``OperationFailed``, the mark still pending).
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

W, H = 200, 40
ZONE = [60, 170, 290, 230]          # unrotated page, top-down: covers the whole picture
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


def _pdf(variant: str, samples: bytes) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    image = _stream(doc, f"<< /Type /XObject /Subtype /Image /Width {W} /Height {H} /ColorSpace /DeviceGray"
                         " /BitsPerComponent 8 >>", samples)
    kept = b" BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET"
    if variant == "pattern":
        cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 200 40]"
                            " /XStep 200 /YStep 40 /Matrix [1 0 0 1 72 622]"
                            f" /Resources << /XObject << /Im1 {image} 0 R >> >> >>",
                       b"q 200 0 0 40 0 0 cm %c\r/Im1 Do Q")
        resources = f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {cell} 0 R >> >>"
        content = b"q /Pattern cs /P1 scn 72 622 200 40 re f Q" + kept
    else:
        group = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Group << /S /Transparency"
                             f" /CS /DeviceGray >> /Resources << /XObject << /Im1 {image} 0 R >> >> >>",
                        b"q 200 0 0 40 72 622 cm %c\r/Im1 Do Q")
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


@pytest.mark.parametrize("variant", ("pattern", "softmask"))
def test_an_image_behind_a_comment_ended_by_cr_under_an_applied_zone_leaves_the_file(variant, tmp_path):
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
    assert not leaked, (
        f"« Appliquer » then « Enregistrer » left the picture under the zone whole in the file ({variant}): "
        "the comment ended by CR hid its Do from the rule of B19")
