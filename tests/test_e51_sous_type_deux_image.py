"""Step 51, security pass t13: an XObject ``/Subtype /Form /Subtype2 /Image`` painted by a tiling
pattern cell is judged a form by the list of what is allowed, while MuPDF paints it as an image;
the picture under the applied zone stays whole in the saved file.

Defect: ``pdf_process_Do`` of MuPDF reads ``/Subtype2`` when ``/Subtype`` is ``/Form`` and, when it
is ``/Image``, loads and paints the XObject as an image (``/Width``, ``/Height``, ``/ColorSpace``,
``/BitsPerComponent`` of the same dictionary, its stream as samples). The rule of B19
(``read`` of ``_unfiltered_picture``, ``app/engine/structure.py``) only looks at ``/Subtype``: it
reads the stream as the content of a form, and samples chosen to tokenize as drawing operators
(``n`` and ``\\0``, 16 bits per sample) pass ``_drawing_tokens`` and ``_operations``. In a cell
(which MuPDF does not filter), the image of the word IMGSECRET sits under the zone: « Appliquer les
caviardages » then « Enregistrer » succeed and the saved file holds every sample of the picture.

Expected (recipe, point 3; B19, B21 to B24): either the pixels under the zone are gone from the
saved file, or « Appliquer » applies nothing (``OperationFailed``, the mark still pending).
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

W, H = 200, 40
ZONE = [60, 170, 290, 230]          # unrotated page, top-down: covers the whole picture
PICTURE = pymupdf.Rect(72, 180, 272, 220)


def _samples() -> bytes:
    """IMGSECRET at 16 bits per gray sample: ink b"\\0\\0", paper b"n\\0" (both tokenize)."""
    src = pymupdf.open()
    page = src.new_page(width=W, height=H)
    page.insert_text((6, 28), "IMGSECRET", fontsize=22, fontname="helv")
    pix = page.get_pixmap(colorspace=pymupdf.csGRAY, dpi=72)
    src.close()
    assert (pix.width, pix.height) == (W, H)
    return b"".join(b"\0\0" if v < 128 else b"n\0" for v in pix.samples)


def _stream(doc: pymupdf.Document, head: str, data: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    doc.update_stream(xref, data, compress=True)
    return xref


def _pdf(fill: bytes | None, samples: bytes, extra: str = "/Subtype2 /Image") -> bytes:
    """The picture painted from a tiling cell filling ``fill``, or drawn by the page itself
    (``fill`` None); ``extra`` holds the keys that make the form painted otherwise."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    picture = _stream(doc, f"<< /Type /XObject /Subtype /Form {extra} /BBox [0 0 1 1]"
                           f" /Width {W} /Height {H} /ColorSpace /DeviceGray /BitsPerComponent 16"
                           " /Decode [0 2] >>", samples)
    if fill is None:
        resources = f"<< /Font << /F1 {font} 0 R >> /XObject << /Fm0 {picture} 0 R >> >>"
        content = b"q 200 0 0 40 72 622 cm /Fm0 Do Q BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET"
    else:
        cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 200 40]"
                            " /XStep 2000 /YStep 2000 /Matrix [1 0 0 1 72 622]"
                            f" /Resources << /XObject << /Fm0 {picture} 0 R >> >> >>",
                       b"q 200 0 0 40 0 0 cm /Fm0 Do Q")
        resources = f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {cell} 0 R >> >>"
        content = b"q /Pattern cs /P1 scn " + fill + b" re f Q BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET"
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


@pytest.mark.parametrize("fill", (b"72 622 200 40", b"0 0 595 842", None),
                         ids=("fill_under_zone", "fill_whole_page", "drawn_by_the_page"))
def test_an_image_by_subtype2_in_a_cell_under_an_applied_zone_leaves_the_file(fill, tmp_path):
    samples = _samples()
    row = samples[2 * (W * 20 + 10): 2 * (W * 20 + 150)]   # a row of samples across the letters
    assert len(set(row[0::2])) == 2
    data = _pdf(fill, samples)

    # precondition, read apart: the page shows the picture under the zone (MuPDF painted the
    # XObject as an image), and the file holds its samples
    src = pymupdf.open(stream=data)
    try:
        shown = src[0].get_pixmap(clip=PICTURE, dpi=72, colorspace=pymupdf.csGRAY)
        assert min(shown.samples) < 64 and max(shown.samples) > 192, "the page does not show the picture"
        assert row in _decompressed(src)
    finally:
        src.close()

    document.open_bytes(data, name="subtype2.pdf", discard=True)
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
        "« Appliquer » then « Enregistrer » left the picture under the zone whole in the file: the rule"
        " of B19 judged a form by /Subtype, MuPDF painted it as an image by /Subtype2")


@pytest.mark.parametrize("extra", ("/Subtype2 /Image", "/Subtype2 /PS", "/PS 1 0 R", "/OPI << >>",
                                   "/Ref << /F (other.pdf) /Page 0 >>"))
def test_a_form_that_a_key_makes_painted_otherwise_is_refused_in_a_cell(extra):
    """Rule of B25: in a cell (which MuPDF does not filter), an XObject is read as an allowed form
    only when it is one without ambiguity, /Subtype /Form and none of /Subtype2, /PS, /OPI, /Ref;
    otherwise « Appliquer » applies nothing (``OperationFailed``) and the mark stays pending.
    Drawn by the page itself, MuPDF filters it as an image (measured), which the case
    ``drawn_by_the_page`` of the test above holds: no sample left in the saved file."""
    document.open_bytes(_pdf(b"72 622 200 40", _samples(), extra), name="subtype2.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [ZONE]}], document.info()["revision"], "draw")
    with pytest.raises(document.OperationFailed):
        structure.apply_redactions(None, document.info()["revision"])
    assert len(structure.marks()["marks"]) == 1
