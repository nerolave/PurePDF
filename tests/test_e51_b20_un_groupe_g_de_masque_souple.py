"""Step 51, B20: a /G group of a soft mask that the page also names as a Form XObject escapes
``_unfiltered_picture``.

Defect: ``_painted`` gave each object the first kind it met, and read the XObjects of the
resources before their ExtGStates and patterns. A Form XObject that the page draws by ``Do``
and that serves too as the /G group of the /SMask of an ExtGState (or as the cell of a tiling
pattern) became a mere "form", and ``_unfiltered_picture`` (rule of B19) never read it. MuPDF
filters the copy drawn by ``Do`` and leaves the original the mask (or the pattern) names, so
the image or the text of that group stays in the saved file while « Appliquer » succeeds.
Measured (t11): when the page draws the form itself, MuPDF writes a filtered copy and the
original is then met as a group only, so the refusal of B19 still comes after the application;
but when the form is named by the resources of a pattern cell (``cell_names_group``), which
MuPDF neither filters nor copies, the group keeps its first kind and the picture is saved
whole. ``_unfiltered_picture`` is also asked, before any application, for each variant.
The same is tried for a Type3 font reached by two paths (its glyph procedure also drawn as a
Form XObject).

Expected (B14, B19): nothing of what the zone covers stays in the saved file, or « Appliquer »
applies nothing (``OperationFailed``, the mark still pending). The rule of B19 judges an
object by each of the roles in which the page uses it, never by the first one found.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

W, H = 200, 40
ZONE = [60, 170, 290, 230]          # unrotated page, top-down: covers the whole picture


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
    inner = f"/Resources << /XObject << /Im1 {image} 0 R >> /Font << /F1 {font} 0 R >> >>"
    if variant.startswith("softmask"):
        body = (b"q 200 0 0 40 72 622 cm /Im1 Do Q" if variant == "softmask_image"
                else b"BT /F1 22 Tf 78 630 Td (TXTSECRET) Tj ET")
        group = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Group << /S /Transparency"
                             f" /CS /DeviceGray >> {inner} >>", body)
        gs = doc.get_new_xref()
        doc.update_object(gs, f"<< /Type /ExtGState /SMask << /Type /Mask /S /Luminosity /G {group} 0 R >> >>")
        resources = (f"<< /Font << /F1 {font} 0 R >> /XObject << /Fm1 {group} 0 R >>"
                     f" /ExtGState << /GS1 {gs} 0 R >> >>")
        content = b"q /Fm1 Do Q q /GS1 gs 0 0 1 rg 72 622 200 40 re f Q" + kept
    elif variant == "cell_names_group":
        # the /G group is named as a Form XObject by the resources of a pattern cell, met before the
        # ExtGState of the page; MuPDF filters neither the cell nor its resources
        group = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Group << /S /Transparency"
                             f" /CS /DeviceGray >> {inner} >>", b"q 200 0 0 40 72 622 cm /Im1 Do Q")
        cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 10 10]"
                            f" /XStep 10 /YStep 10 /Resources << /XObject << /Fm1 {group} 0 R >> >> >>",
                       b"0 0 5 5 re f")
        gs = doc.get_new_xref()
        doc.update_object(gs, f"<< /Type /ExtGState /SMask << /Type /Mask /S /Luminosity /G {group} 0 R >> >>")
        resources = (f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {cell} 0 R >>"
                     f" /ExtGState << /GS1 {gs} 0 R >> >>")
        content = b"q /Pattern cs /P1 scn 300 100 50 50 re f Q q /GS1 gs 0 0 1 rg 72 622 200 40 re f Q" + kept
    elif variant == "pattern_form":
        cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /Subtype /Form"
                            " /BBox [0 0 200 40] /XStep 200 /YStep 40 /Matrix [1 0 0 1 72 622]"
                            f" {inner} >>", b"q 200 0 0 40 0 0 cm /Im1 Do Q")
        resources = f"<< /Font << /F1 {font} 0 R >> /XObject << /Fm1 {cell} 0 R >> /Pattern << /P1 {cell} 0 R >> >>"
        content = b"q /Fm1 Do Q q /Pattern cs /P1 scn 72 622 200 40 re f Q" + kept
    else:  # type3_two_paths: the glyph procedure of A is also drawn as a Form XObject
        proc_a = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 200 40]"
                              f" /Resources << /XObject << /Im1 {image} 0 R >> >> >>",
                         b"200 0 d0 q 200 0 0 40 0 300 cm /Im1 Do Q")
        t3 = doc.get_new_xref()
        doc.update_object(t3, "<< /Type /Font /Subtype /Type3 /FontBBox [0 0 200 40] /FontMatrix [1 0 0 1 0 0]"
                              f" /CharProcs << /A {proc_a} 0 R >> /Encoding << /Type /Encoding"
                              " /Differences [65 /A] >> /FirstChar 65 /LastChar 65 /Widths [200]"
                              f" /Resources << /XObject << /Im1 {image} 0 R >> >> >>")
        resources = (f"<< /Font << /F1 {font} 0 R /T3 {t3} 0 R >> /XObject << /Fm1 {proc_a} 0 R >> >>")
        content = b"q 1 0 0 1 72 322 cm /Fm1 Do Q BT /T3 1 Tf 72 322 Td (A) Tj ET" + kept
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


@pytest.mark.parametrize("variant", ("softmask_image", "softmask_text", "cell_names_group", "pattern_form",
                                     "type3_two_paths"))
def test_an_object_painted_in_two_roles_under_an_applied_zone_leaves_the_file(variant, tmp_path):
    samples = _picture()
    secret = b"(TXTSECRET)" if variant == "softmask_text" else samples[W * 20 + 10: W * 20 + 150]
    assert variant == "softmask_text" or len(set(secret)) > 2

    # precondition, read apart: the page uses the object in two roles, and the file holds the secret
    data = _pdf(variant, samples)
    src = pymupdf.open(stream=data)
    try:
        assert secret in _decompressed(src)
        assert len(set(src[0].get_pixmap(clip=pymupdf.Rect(72, 180, 272, 220), dpi=72,
                                         colorspace=pymupdf.csGRAY).samples)) > 2
        # the rule of B19 sees the group (or the cell) in that role, whatever role was met first
        assert structure._unfiltered_picture(src[0]), f"the object of two roles escapes the rule of B19 ({variant})"
    finally:
        src.close()

    document.open_bytes(data, name=f"{variant}.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [ZONE]}], document.info()["revision"], "draw")
    try:
        structure.apply_redactions(None, document.info()["revision"])
    except document.OperationFailed:
        # applying nothing is an honest issue (B14, B19): the mark must then still be pending
        assert len(structure.marks()["marks"]) == 1
        return
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        assert "KEPTWORD" in out[0].get_text()
        leaked = secret in _decompressed(out)
    finally:
        out.close()
    assert not leaked, f"« Appliquer » then « Enregistrer » left what the zone covers in the file ({variant})"
