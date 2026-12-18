"""Step 51, security pass t16 (after B30): a shading pattern whose ``/PatternType`` is the real
``1.6`` escapes the rule of B30, and the sampled shading it paints under the zone stays whole in the
saved file after « Appliquer les caviardages » then « Enregistrer ».

Defect: ``pattern`` of ``_unfiltered_picture`` (``app/engine/structure.py``) takes an entry of
/Pattern for a shading pattern only when ``/PatternType`` is exactly the atom ``2``; any other value
is read as a tiling cell, whose (empty) content passes. MuPDF reads the type by ``pdf_to_int``,
which rounds ``1.6`` to 2, and paints the pattern as a shading pattern: its ``/Shading``, a
function-based shading of a sampled function holding a picture of the word IMGSECRET, is never
judged by ``plain_shading``. The page fills itself with the pattern by a path the zone does not
cover, so MuPDF's redaction keeps the fill, the pattern and the samples.

Expected (recipe, point 3; B30): either the picture under the zone is gone from the saved file, or
« Appliquer » applies nothing (``OperationFailed``, the mark still pending).
"""

from __future__ import annotations

import pymupdf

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


def _pdf(samples: bytes, pattern_type: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    function = _stream(doc, f"<< /FunctionType 0 /Domain [0 1 0 1] /Range [0 1] /Size [{W} {H}]"
                            " /BitsPerSample 8 >>", samples)
    shading = doc.get_new_xref()
    doc.update_object(shading, "<< /ShadingType 1 /ColorSpace /DeviceGray /Domain [0 1 0 1]"
                               f" /Matrix [200 0 0 40 72 622] /Function {function} 0 R >>")
    pattern = _stream(doc, f"<< /Type /Pattern /PatternType {pattern_type} /Shading {shading} 0 R"
                           " /Matrix [1 0 0 1 0 0] >>", b"q Q")
    content = (b"q 1 g 0 0 595 842 re f Q q /Pattern cs /P1 scn 0 0 595 842 re f Q"
               b" BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {pattern} 0 R >> >>")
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
    """A precondition: it fails by RuntimeError, never by the AssertionError of the defect."""
    if not condition:
        raise RuntimeError(message)


def test_a_real_pattern_type_hides_a_sampled_shading_from_the_rule_of_b30(tmp_path):
    samples = _samples()
    row = samples[W * 20 + 10: W * 20 + 150]   # a row of samples across the letters
    _require(len(set(row)) > 2, "the row does not cross the letters")
    data = _pdf(samples, "1.6")

    # precondition, read apart: MuPDF paints the pattern as a shading pattern, the picture shows
    # under the zone, and the file holds the samples
    src = pymupdf.open(stream=data)
    try:
        shown = src[0].get_pixmap(clip=PICTURE, dpi=72, colorspace=pymupdf.csGRAY)
        _require(min(shown.samples) < 64 and max(shown.samples) > 192, "the page does not show the picture")
        _require(row in _decompressed(src), "the file does not hold the samples")
    finally:
        src.close()

    document.open_bytes(data, name="pattern.pdf", discard=True)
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
        shown = out[0].get_pixmap(clip=PICTURE, dpi=72, colorspace=pymupdf.csGRAY)
    finally:
        out.close()
    assert not leaked, (
        "« Appliquer » then « Enregistrer » left the sampled picture under the zone whole in the file:"
        f" /PatternType 1.6 is read as a cell by the rule, as a shading pattern by MuPDF"
        f" (the zone shows min {min(shown.samples)} max {max(shown.samples)})")
