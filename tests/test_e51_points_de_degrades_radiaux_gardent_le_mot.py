"""Step 51, security pass t16 (after B30): a word drawn under the zone by dots, each dot a plain
radial shading (``/ShadingType 3``, ``/FunctionType 2``, the only kind B30 still allows), stays
whole in the saved file after « Appliquer les caviardages » then « Enregistrer ».

Defect: rule 3 of ``_unfiltered_picture`` (``plain_shading``, ``app/engine/structure.py``) takes an
axial or radial shading of /FunctionType 2 for one that « can hold no data », and lets ``sh`` paint
it under the zone. MuPDF's redaction removes no shading: a radial shading with ``/Extend [false
false]`` paints a disk, so a word drawn dot by dot (``q 1 0 0 1 x y cm /D sh Q``) is a bitmap kept
whole in the page content, under the black rectangle. The same word drawn by filled paths is removed
(``PDF_REDACT_LINE_ART_REMOVE_IF_COVERED``).

Expected (recipe, point 3: « la portion d'image sous la zone n'est plus dans le fichier »; B30):
either the dots under the zone are gone from the saved file, or « Appliquer » applies nothing
(``OperationFailed``, the mark still pending).
"""

from __future__ import annotations

import re

import pymupdf

from app.engine import document, structure

W, H = 200, 40
ZONE = [60, 170, 290, 230]          # unrotated page, top-down: covers the whole picture
PICTURE = pymupdf.Rect(72, 180, 272, 220)
DOT = rb"/[^\s/]+\s+sh\b"   # any name: the filter of MuPDF may rename the resource


def _dots() -> list[tuple[int, int]]:
    """The dark pixels, on a grid of 2, of the word IMGSECRET at 22 pt, in PDF coordinates."""
    src = pymupdf.open()
    page = src.new_page(width=W, height=H)
    page.insert_text((6, 28), "IMGSECRET", fontsize=22, fontname="helv")
    pix = page.get_pixmap(colorspace=pymupdf.csGRAY, dpi=72)
    src.close()
    return [(72 + x, 622 + (H - 1 - y)) for y in range(0, H, 2) for x in range(0, W, 2)
            if pix.samples[y * W + x] < 100]


def _stream(doc: pymupdf.Document, head: str, data: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    doc.update_stream(xref, data, compress=True)
    return xref


def _pdf(dots: list[tuple[int, int]]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    shading = doc.get_new_xref()
    doc.update_object(shading, "<< /ShadingType 3 /ColorSpace /DeviceGray /Coords [0 0 0 0 0 1.4]"
                               " /Function << /FunctionType 2 /Domain [0 1] /C0 [0] /C1 [0] /N 1 >>"
                               " /Extend [false false] >>")
    content = b"".join(b"q 1 0 0 1 %d %d cm /D sh Q\n" % dot for dot in dots)
    content += b"BT /F1 12 Tf 72 400 Td (KEPTWORD) Tj ET"
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> /Shading << /D {shading} 0 R >> >>")
    doc.xref_set_key(page.xref, "Contents", f"{_stream(doc, '<<>>', content)} 0 R")
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _page_content(doc: pymupdf.Document) -> bytes:
    return b"".join(doc.xref_stream(x) or b"" for x in doc[0].get_contents())


def _require(condition: bool, message: str) -> None:
    """A precondition: it fails by RuntimeError, never by the AssertionError of the defect."""
    if not condition:
        raise RuntimeError(message)


def test_a_word_drawn_by_plain_radial_shadings_under_the_zone_stays_in_the_file(tmp_path):
    dots = _dots()
    _require(len(dots) > 100,f"the word gives too few dots ({len(dots)})")
    data = _pdf(dots)

    # precondition, read apart: the page shows the word under the zone, painted by the dots only
    src = pymupdf.open(stream=data)
    try:
        shown = src[0].get_pixmap(clip=PICTURE, dpi=72, colorspace=pymupdf.csGRAY)
        _require(min(shown.samples) < 64 and max(shown.samples) > 192, "the page does not show the word")
        painted = len(re.findall(DOT, _page_content(src)))
        _require(painted == len(dots), f"the content paints {painted} dots of {len(dots)}")
        _require("IMGSECRET" not in src[0].get_text(), "the word is text, not dots")
    finally:
        src.close()

    document.open_bytes(data, name="dots.pdf", discard=True)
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
        content = _page_content(out)
        kept = len(re.findall(DOT, content))
        # the picture rebuilt from the dots the saved file keeps, without the black rectangle
        rebuilt = b"".join(m.group(0) + b" Q\n" for m in re.finditer(rb"q\s+1 0 0 1 \S+ \S+ cm\s+/[^\s/]+\s+sh", content))
        out[0].clean_contents()
        out.update_stream(out[0].get_contents()[0], rebuilt)
        again = out[0].get_pixmap(clip=PICTURE, dpi=72, colorspace=pymupdf.csGRAY)
    finally:
        out.close()
    assert kept < len(dots) // 10, (
        f"« Appliquer » then « Enregistrer » left {kept} of the {len(dots)} dots of the word under the zone"
        f" in the page content; drawn without the black rectangle they show the word again"
        f" (min {min(again.samples)} max {max(again.samples)})")
