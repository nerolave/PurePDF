"""Step 51, B30 (found as B26 by the security pass t13): a function-based shading (``/ShadingType 1``) whose sampled function
(``/FunctionType 0``) holds a picture of the word IMGSECRET, painted by ``sh`` under the zone, stays
whole in the saved file after « Appliquer les caviardages » then « Enregistrer ».

Defect: MuPDF's redaction removes text, image pixels and covered paths, never a shading; the rule of
B19 (``_OPERANDS`` and ``read`` of ``_unfiltered_picture``, ``app/engine/structure.py``) allows ``sh``
without reading the shading it names. A sampled function is a bitmap: the page shows the picture
under the zone, the black rectangle covers it, and the samples stay in the file, in the page content
as in a tiling pattern cell.

Expected (recipe, point 3: « la portion d'image sous la zone n'est plus dans le fichier »): either
the picture under the zone is gone from the saved file, or « Appliquer » applies nothing
(``OperationFailed``, the mark still pending). Since B30, the whole category: on a page with a
zone, only an axial or radial shading whose functions are all of /FunctionType 2, or of
/FunctionType 3 built of allowed ones, is allowed, wherever MuPDF paints it; any other one (sampled,
mesh, PostScript function, function missing, a shading held by a stream) refuses with the cause
``unfiltered_shading``. Since B32 (security pass t16), an ordinary axial or radial shading refuses
too: MuPDF's redaction removes no shading at all.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

W, H = 200, 40
ZONE = [60, 170, 290, 230]          # unrotated page, top-down: covers the whole picture
PICTURE = pymupdf.Rect(72, 180, 272, 220)


def _samples() -> bytes:
    src = pymupdf.open()
    page = src.new_page(width=W, height=H)
    page.insert_text((6, 28), "IMGSECRET", fontsize=22, fontname="helv")
    pix = page.get_pixmap(colorspace=pymupdf.csGRAY, dpi=72)
    src.close()
    rows = [bytes(pix.samples[r * W:(r + 1) * W]) for r in range(H)]
    return b"".join(reversed(rows))  # the domain of the function grows upwards


def _stream(doc: pymupdf.Document, head: str, data: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    doc.update_stream(xref, data, compress=True)
    return xref


def _pdf(where: str, samples: bytes) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    function = _stream(doc, f"<< /FunctionType 0 /Domain [0 1 0 1] /Range [0 1] /Size [{W} {H}]"
                            " /BitsPerSample 8 >>", samples)
    shading = doc.get_new_xref()
    at = "200 0 0 40 72 622" if where == "page" else "200 0 0 40 0 0"
    doc.update_object(shading, "<< /ShadingType 1 /ColorSpace /DeviceGray /Domain [0 1 0 1]"
                               f" /Matrix [{at}] /Function {function} 0 R >>")
    if where == "page":
        resources = f"<< /Font << /F1 {font} 0 R >> /Shading << /Sh0 {shading} 0 R >> >>"
        content = b"q 72 622 200 40 re W n /Sh0 sh Q"
    else:
        cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 200 40]"
                            " /XStep 2000 /YStep 2000 /Matrix [1 0 0 1 72 622]"
                            f" /Resources << /Shading << /Sh0 {shading} 0 R >> >> >>", b"q /Sh0 sh Q")
        resources = f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {cell} 0 R >> >>"
        content = b"q /Pattern cs /P1 scn 0 0 595 842 re f Q"
    content += b" BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET"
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


def _require(condition: bool, message: str) -> None:
    """A precondition: it fails by RuntimeError, never by the AssertionError the xfail awaits."""
    if not condition:
        raise RuntimeError(message)


@pytest.mark.parametrize("where", ("page", "cell"))
def test_a_sampled_shading_under_an_applied_zone_leaves_the_file(where, tmp_path):
    samples = _samples()
    row = samples[W * 20 + 10: W * 20 + 150]   # a row of samples across the letters
    _require(len(set(row)) > 2, "the row does not cross the letters")
    data = _pdf(where, samples)

    # precondition, read apart: the page shows the picture under the zone, the file holds it
    src = pymupdf.open(stream=data)
    try:
        shown = src[0].get_pixmap(clip=PICTURE, dpi=72, colorspace=pymupdf.csGRAY)
        _require(min(shown.samples) < 64 and max(shown.samples) > 192, "the page does not show the picture")
        _require(row in _decompressed(src), "the file does not hold the samples")
    finally:
        src.close()

    document.open_bytes(data, name=f"{where}.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [ZONE]}], document.info()["revision"], "draw")
    try:
        structure.apply_redactions(None, document.info()["revision"])
    except document.OperationFailed:
        _require(len(structure.marks()["marks"]) == 1, "a refused apply did not keep the mark")
        return
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        _require("KEPTWORD" in out[0].get_text(), "the word outside the zone is gone")
        leaked = row in _decompressed(out)
    finally:
        out.close()
    assert not leaked, (
        f"« Appliquer » then « Enregistrer » left the picture of the shading under the zone whole in the file ({where})")


def _refused(data: bytes) -> str | None:
    """The cause of the refusal of « Tout appliquer » with a zone far from the shading; None if applied."""
    document.open_bytes(data, name="shading.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [[60, 380, 300, 420]]}], document.info()["revision"], "draw")
    try:
        structure.apply_redactions(None, document.info()["revision"])
    except document.OperationFailed as exc:
        _require(len(structure.marks()["marks"]) == 1, "a refused apply did not keep the mark")
        _require("KEPT" not in exc.detail + str(exc.extra), "the refusal names a word of the document")
        return exc.extra.get("cause")
    return None


AXIAL = "<< /FunctionType 2 /Domain [0 1] /C0 [0] /C1 [1] /N 1 >>"
AXIAL_HEAD = "<< /ShadingType 2 /ColorSpace /DeviceGray /Coords [72 700 272 700]"
RADIAL_HEAD = "<< /ShadingType 3 /ColorSpace /DeviceGray /Coords [100 700 0 100 700 50]"
STITCHED = f"<< /FunctionType 3 /Domain [0 1] /Bounds [0.5] /Encode [0 1 0 1] /Functions [{AXIAL} {AXIAL}] >>"
MESH = " /BitsPerCoordinate 8 /BitsPerComponent 8 /Decode [0 595 0 842 0 1]"
PAINTERS = ("page", "unused", "form", "cell", "pattern", "smask", "type3")


def _object(doc: pymupdf.Document, head: str, data: bytes | None) -> int:
    if data is not None:
        return _stream(doc, head, data)
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    return xref


def _shading_pdf(shading: str, function: tuple[str, bytes | None] | None, painter: str,
                 data: bytes | None = None) -> bytes:
    """A page of a word and, far from the zone, a shading ``shading`` (a stream when ``data``)
    of ``function`` (its source and its stream data, None for a dictionary), painted by
    ``painter``: ``sh`` of the page, of a form, of a tiling cell, of a soft mask group, of a Type3
    glyph, a shading pattern by ``scn``, or ``unused`` (only held by the resources)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    head = shading
    if function is not None:
        head += f" /Function {_object(doc, function[0], function[1])} 0 R"
    sx = _object(doc, head + " >>", data)
    held = f"/Shading << /Sh0 {sx} 0 R >>"
    paint = b"q 72 700 200 40 re W n /Sh0 sh Q"
    fonts = f"/F1 {font} 0 R"
    res, content = "", b""
    if painter == "page":
        res, content = held, paint
    elif painter == "unused":
        res = held
    elif painter == "form":
        form = _stream(doc, f"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Resources << {held} >> >>", paint)
        res, content = f"/XObject << /X1 {form} 0 R >>", b"q /X1 Do Q"
    elif painter == "cell":
        cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 595 842]"
                            f" /XStep 2000 /YStep 2000 /Resources << {held} >> >>", paint)
        res, content = f"/Pattern << /P1 {cell} 0 R >>", b"q /Pattern cs /P1 scn 72 700 200 40 re f Q"
    elif painter == "pattern":
        pat = _object(doc, f"<< /Type /Pattern /PatternType 2 /Shading {sx} 0 R >>", None)
        res, content = f"/Pattern << /P1 {pat} 0 R >>", b"q /Pattern cs /P1 scn 72 700 200 40 re f Q"
    elif painter == "smask":
        group = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 595 842]"
                             f" /Group << /S /Transparency /CS /DeviceGray >> /Resources << {held} >> >>", paint)
        res = f"/ExtGState << /G1 << /SMask << /S /Luminosity /G {group} 0 R >> >> >>"
        content = b"q /G1 gs 0 g 72 700 200 40 re f Q"
    elif painter == "type3":
        glyph = _stream(doc, "<<>>", b"1000 0 0 0 1000 1000 d1 /Sh0 sh")
        t3 = _object(doc, "<< /Type /Font /Subtype /Type3 /FontBBox [0 0 1000 1000] /FontMatrix [0.001 0 0 0.001 0 0]"
                          f" /CharProcs << /a {glyph} 0 R >> /Encoding << /Type /Encoding /Differences [97 /a] >>"
                          f" /FirstChar 97 /LastChar 97 /Widths [1000] /Resources << {held} >> >>", None)
        fonts += f" /T3 {t3} 0 R"
        content = b"BT /T3 20 Tf 72 700 Td (a) Tj ET"
    content += b" BT /F1 12 Tf 72 420 Td (KEPTWORD) Tj ET"
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << {fonts} >> {res} >>")
    doc.xref_set_key(page.xref, "Contents", f"{_stream(doc, '<<>>', content)} 0 R")
    out = doc.tobytes()
    doc.close()
    return out


@pytest.mark.parametrize("painter", PAINTERS)
def test_an_ordinary_axial_or_radial_shading_on_a_redacted_page_is_refused_too(painter):
    # B32 of step 51 (security pass t16): MuPDF removes no shading, not even an ordinary one, so
    # a page with a zone refuses every shading, far from the zone too
    for pdf in (_shading_pdf(AXIAL_HEAD, (AXIAL, None), painter),
                _shading_pdf(RADIAL_HEAD, (STITCHED, None), painter),
                _shading_pdf(AXIAL_HEAD, (f"[{AXIAL}]", None), painter)):
        src = pymupdf.open(stream=pdf)
        try:
            assert structure._unfiltered_picture(src[0]) == "unfiltered_shading", painter
        finally:
            src.close()
        # an unused resource of the page leaves the filtered page, as in the test below
        if painter != "unused":
            assert _refused(pdf) == "unfiltered_shading", painter


SAMPLED = ("<< /FunctionType 0 /Domain [0 1] /Range [0 1] /Size [4] /BitsPerSample 8 >>", bytes((0, 64, 128, 255)))
# (shading, function, stream data of the shading, whether MuPDF paints it: a shading it cannot
# load, it drops from the filtered page content, so only the rule itself is asked then)
SHADINGS = {
    "sampled function": (AXIAL_HEAD, SAMPLED, None, True),
    "postscript function": (AXIAL_HEAD, ("<< /FunctionType 4 /Domain [0 1] /Range [0 1] >>", b"{ 0.5 mul }"), None, True),
    "stitching of a sampled one": (RADIAL_HEAD, ("<< /FunctionType 3 /Domain [0 1] /Bounds [0.5] /Encode [0 1 0 1]"
                                                 f" /Functions [{AXIAL} 99 0 R] >>", None), None, True),
    "array holding a sampled one": (AXIAL_HEAD, ("[99 0 R]", None), None, True),
    "function held by a stream": (AXIAL_HEAD, (AXIAL, b" "), None, True),
    "function missing": (AXIAL_HEAD, None, None, False),
    "function-based": ("<< /ShadingType 1 /ColorSpace /DeviceGray", (AXIAL, None), None, True),
    "free-form mesh": ("<< /ShadingType 4 /ColorSpace /DeviceGray /BitsPerFlag 8" + MESH, None, b"\x00\x10\x10\x00", True),
    "lattice mesh": ("<< /ShadingType 5 /ColorSpace /DeviceGray /VerticesPerRow 2" + MESH, None, b"\x10\x10\x00", True),
    "coons mesh": ("<< /ShadingType 6 /ColorSpace /DeviceGray /BitsPerFlag 8" + MESH, None, b"\x00", True),
    "tensor mesh": ("<< /ShadingType 7 /ColorSpace /DeviceGray /BitsPerFlag 8" + MESH, None, b"\x00", True),
    "axial held by a stream": (AXIAL_HEAD, (AXIAL, None), b"\x00", True),
}


def _with_sampled(pdf: bytes) -> bytes:
    """``pdf`` whose reference ``99 0 R`` names a sampled function of its own."""
    doc = pymupdf.open(stream=pdf)
    xref = _stream(doc, *SAMPLED)
    for x in range(1, doc.xref_length()):
        src = doc.xref_object(x, compressed=True)
        if "99 0 R" in src:
            doc.update_object(x, src.replace("99 0 R", f"{xref} 0 R"))
    out = doc.tobytes()
    doc.close()
    return out


@pytest.mark.parametrize("painter", PAINTERS)
@pytest.mark.parametrize("kind", list(SHADINGS))
def test_a_shading_that_may_hold_data_refuses_the_whole_page(kind, painter):
    shading, function, data, painted = SHADINGS[kind]
    pdf = _with_sampled(_shading_pdf(shading, function, painter, data))
    src = pymupdf.open(stream=pdf)
    try:
        cause = structure._unfiltered_picture(src[0])
    finally:
        src.close()
    assert cause == "unfiltered_shading", (kind, painter)
    # an unused resource of the page, or a shading MuPDF cannot load, leaves the filtered page
    if painted and painter != "unused":
        assert _refused(pdf) == "unfiltered_shading", (kind, painter)
