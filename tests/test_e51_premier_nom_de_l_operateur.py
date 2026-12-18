"""Step 51, security pass t12: the list of what is allowed reads the operand of ``Do``, ``gs`` and
``scn`` as the token just before the operator, while MuPDF takes the first name seen since the
previous operator; an image painted by a pattern cell stays whole in the saved file.

Defect: MuPDF keeps, for each operator, the first name of its operands in ``csi->name`` and puts
a second one aside (the tag and properties of ``BDC``), so ``/Im1 /Fm0 Do`` paints the image
``Im1``, ``/GSm /GS0 gs`` sets the state ``GSm`` and ``/P2 1 scn`` fills with the pattern ``P2``.
The rule of B19 (``_unfiltered_picture`` and ``_drawing_tokens`` of ``app/engine/structure.py``)
takes ``tokens[k - 1]`` for the operand: it judges the harmless form ``Fm0``, the plain state
``GS0``, and a colour given by numbers. In a tiling pattern cell (which MuPDF does not filter),
these three forms paint an image of the word IMGSECRET under the zone: « Appliquer les
caviardages » then « Enregistrer » succeed, a black rectangle covers the place, and the saved file
holds every sample of the image.

Expected (recipe, point 3; B19, B21 to B23): either the pixels under the zone are gone from the
saved file, or « Appliquer » applies nothing (``OperationFailed``, the mark still pending).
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


def _cell(doc: pymupdf.Document, resources: str, content: bytes, matrix: str) -> int:
    return _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 200 40]"
                        f" /XStep 200 /YStep 40 /Matrix [{matrix}] /Resources {resources} >>", content)


def _pdf(variant: str, samples: bytes) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    image = _stream(doc, f"<< /Type /XObject /Subtype /Image /Width {W} /Height {H} /ColorSpace /DeviceGray"
                         " /BitsPerComponent 8 >>", samples)
    harmless = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 1 1] >>", b"0 0 m h n")
    kept = b" BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET"
    at = "1 0 0 1 72 622"
    if variant == "Do":
        cell = _cell(doc, f"<< /XObject << /Im1 {image} 0 R /Fm0 {harmless} 0 R >> >>",
                     b"q 200 0 0 40 0 0 cm /Im1 /Fm0 Do Q", at)
    elif variant == "gs":
        group = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 200 40] /Group << /S /Transparency"
                             f" /CS /DeviceGray >> /Resources << /XObject << /Im1 {image} 0 R >> >> >>",
                        b"q 200 0 0 40 0 0 cm /Im1 Do Q")
        masked = doc.get_new_xref()
        doc.update_object(masked, f"<< /Type /ExtGState /SMask << /Type /Mask /S /Luminosity /G {group} 0 R >> >>")
        plain = doc.get_new_xref()
        doc.update_object(plain, "<< /Type /ExtGState /ca 1 >>")
        cell = _cell(doc, f"<< /ExtGState << /GSm {masked} 0 R /GS0 {plain} 0 R >> >>",
                     b"q /GSm /GS0 gs 0 0 1 rg 0 0 200 40 re f Q", at)
    else:  # "scn": a pattern of the cell named before a number
        inner = _cell(doc, f"<< /XObject << /Im1 {image} 0 R >> >>", b"q 200 0 0 40 0 0 cm /Im1 Do Q",
                      "1 0 0 1 0 0")
        cell = _cell(doc, f"<< /Pattern << /P2 {inner} 0 R >> >>",
                     b"q /Pattern cs /P2 1 scn 0 0 200 40 re f Q", at)
    resources = f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {cell} 0 R >> >>"
    content = b"q /Pattern cs /P1 scn 72 622 200 40 re f Q" + kept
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


@pytest.mark.parametrize("variant", ("Do", "gs", "scn"))
def test_an_image_named_first_before_the_operator_under_an_applied_zone_leaves_the_file(variant, tmp_path):
    samples = _picture()
    row = samples[W * 20 + 10: W * 20 + 150]   # a row of samples across the letters
    assert len(set(row)) > 2
    data = _pdf(variant, samples)

    # precondition, read apart: the page shows the picture under the zone (MuPDF painted the first
    # name), and the file holds its samples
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
        "the rule of B19 judged the last operand, MuPDF painted the first name")
