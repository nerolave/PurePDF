"""Step 51, security pass t11: a key held by an indirect reference hides a container from the
rule of B19; the image it paints stays whole in the saved file.

Defect: ISO 32000 (7.3.10) lets any value of a dictionary be an indirect reference, and MuPDF
resolves it: a tiling pattern whose ``/PatternType`` is ``N 0 R`` (N holding 1), a Form XObject
whose ``/Subtype`` is ``N 0 R`` (N holding /Form) and whose resources hold such a pattern, a
Type3 font whose ``/Subtype`` is ``N 0 R`` (N holding /Type3) are each painted as the direct
form would be: the page shows the picture (the word IMGSECRET) under the zone. ``_painted`` and
``_type3_fonts`` of ``app/engine/structure.py`` compare the raw text ``xref_get_key`` gives
(``("int", "1")``, ``"/Form"``, ``"/Type3"``) and get ``("xref", "N 0 R")``: the pattern cell,
the form (and what its resources hold) and the font are not walked, ``_unfiltered_picture``
finds nothing, « Appliquer les caviardages » then « Enregistrer » succeed, a black rectangle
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


def _obj(doc: pymupdf.Document, text: str) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, text)
    return xref


def _pdf(variant: str, samples: bytes) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = _obj(doc, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    image = _stream(doc, f"<< /Type /XObject /Subtype /Image /Width {W} /Height {H} /ColorSpace /DeviceGray"
                         " /BitsPerComponent 8 >>", samples)
    kept = b" BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET"
    cell_head = ("<< /Type /Pattern /PaintType 1 /TilingType 1 /BBox [0 0 200 40]"
                 " /XStep 200 /YStep 40 /Matrix [1 0 0 1 72 622]"
                 f" /Resources << /XObject << /Im1 {image} 0 R >> >>")
    if variant == "pattern_type":
        cell = _stream(doc, cell_head + f" /PatternType {_obj(doc, '1')} 0 R >>", b"q 200 0 0 40 0 0 cm /Im1 Do Q")
        resources = f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {cell} 0 R >> >>"
        content = b"q /Pattern cs /P1 scn 72 622 200 40 re f Q" + kept
    elif variant == "form_subtype":
        cell = _stream(doc, cell_head + " /PatternType 1 >>", b"q 200 0 0 40 0 0 cm /Im1 Do Q")
        form = _stream(doc, f"<< /Type /XObject /Subtype {_obj(doc, '/Form')} 0 R /BBox [0 0 595 842]"
                            f" /Resources << /Pattern << /P1 {cell} 0 R >> >> >>",
                       b"q /Pattern cs /P1 scn 72 622 200 40 re f Q")
        resources = f"<< /Font << /F1 {font} 0 R >> /XObject << /Fm1 {form} 0 R >> >>"
        content = b"q /Fm1 Do Q" + kept
    else:
        # the glyph A paints the picture; the B kept lower down keeps the font, and the procedure of A
        proc_a = _stream(doc, "<<>>", b"200 0 d0 q 200 0 0 40 0 0 cm /Im1 Do Q")
        proc_b = _stream(doc, "<<>>", b"10 0 0 0 10 10 d1 0 0 10 10 re f")
        t3 = _obj(doc, f"<< /Type /Font /Subtype {_obj(doc, '/Type3')} 0 R /FontBBox [0 0 200 40]"
                       f" /FontMatrix [1 0 0 1 0 0] /CharProcs << /A {proc_a} 0 R /B {proc_b} 0 R >>"
                       " /Encoding << /Type /Encoding /Differences [65 /A /B] >> /FirstChar 65 /LastChar 66"
                       f" /Widths [200 10] /Resources << /XObject << /Im1 {image} 0 R >> >> >>")
        resources = f"<< /Font << /F1 {font} 0 R /T3 {t3} 0 R >> >>"
        content = b"BT /T3 1 Tf 72 622 Td (A) Tj ET BT /T3 1 Tf 72 100 Td (B) Tj ET" + kept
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


@pytest.mark.parametrize("variant", ("pattern_type", "form_subtype", "type3_subtype"))
def test_a_container_whose_key_is_indirect_under_an_applied_zone_leaves_the_file(variant, tmp_path):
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
        "a key held by reference hid the container from the rule of B19")
