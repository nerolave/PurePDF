"""Step 51, security pass of the closing: a page whose /Resources are inherited from the page
tree keeps, in the saved file, the original of the Form XObject or of the image a zone erased.

Defect: the page has no /Resources of its own, it reads them from its /Pages node (a PDF may
do so, ISO 32000 7.7.3.4). It draws a Form XObject holding a word, or an image. A zone is
posed over the word (or over the left half of the image), « Appliquer les caviardages » then
« Enregistrer »: the page shows the zone erased, but the /Resources of the /Pages node still
name the original Form XObject, or the original image, so the save keeps it, whole: the word
reads in the decompressed stream of the form, the pixels under the zone in the image.

Expected (recipe, point 3): once applied and saved, the text and the portion of image under
the zone are nowhere in the file, in no object the PDF holds.
"""

from __future__ import annotations

import numpy as np
import pymupdf
import pytest

from app.engine import document, structure

SECRET = "SECRETXQZ"
KEPT = "KEEPMEXQZ"
W, H = 80, 40
IMAGE_AT = pymupdf.Rect(72, 842 - 640, 232, 842 - 560)  # where the page draws the image (top down)
LEFT_HALF = pymupdf.Rect(IMAGE_AT.x0, IMAGE_AT.y0, IMAGE_AT.x0 + IMAGE_AT.width / 2, IMAGE_AT.y1)


def _stripes() -> bytes:
    return bytes(((x // 2) % 2) * 255 for _y in range(H) for x in range(W))


def _stream(doc: pymupdf.Document, head: str, data: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    doc.update_stream(xref, data)
    return xref


def _pdf(variant: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    kept = f"BT /F1 14 Tf 72 300 Td ({KEPT}) Tj ET".encode()
    if variant.startswith("form"):
        form = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 595 842]"
                            f" /Resources << /Font << /F1 {font} 0 R >> >> >>",
                       f"BT /F1 14 Tf 72 600 Td ({SECRET}) Tj ET ".encode() + kept)
        inherited = f"<< /Font << /F1 {font} 0 R >> /XObject << /Fm1 {form} 0 R >> >>"
        content = b"q /Fm1 Do Q"
    else:
        image = _stream(doc, f"<< /Type /XObject /Subtype /Image /Width {W} /Height {H}"
                             " /ColorSpace /DeviceGray /BitsPerComponent 8 >>", _stripes())
        inherited = f"<< /Font << /F1 {font} 0 R >> /XObject << /Im1 {image} 0 R >> >>"
        content = b"q 160 0 0 80 72 560 cm /Im1 Do Q " + kept
    parent = int(doc.xref_get_key(page.xref, "Parent")[1].split()[0])
    if variant.endswith("_deep"):  # page -> node without resources -> root node holding them
        middle = doc.get_new_xref()
        doc.update_object(middle, f"<< /Type /Pages /Kids [{page.xref} 0 R] /Count 1 /Parent {parent} 0 R >>")
        doc.xref_set_key(parent, "Kids", f"[{middle} 0 R]")
        doc.xref_set_key(page.xref, "Parent", f"{middle} 0 R")
    doc.xref_set_key(parent, "Resources", inherited)
    doc.xref_set_key(page.xref, "Resources", "null")
    doc.xref_set_key(page.xref, "Contents", f"{_stream(doc, '<<>>', content)} 0 R")
    data = doc.tobytes(garbage=3)
    doc.close()
    return data


def _decompressed(doc: pymupdf.Document) -> bytes:
    out = b""
    for xref in range(1, doc.xref_length()):
        out += (doc.xref_object(xref) or "").encode("latin-1", "replace")
        if doc.xref_is_stream(xref):
            out += doc.xref_stream(xref) or b""
    return out


def _left_halves(doc: pymupdf.Document) -> list[list[int]]:
    """For each image of the file of the size drawn, the values of its left half (under the zone)."""
    out = []
    for xref in range(1, doc.xref_length()):
        if doc.xref_get_key(xref, "Subtype") != ("name", "/Image"):
            continue
        pix = pymupdf.Pixmap(doc, xref)
        if (pix.width, pix.height) != (W, H):
            continue
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(H, W, pix.n)
        out.append(sorted(set(arr[:, : W // 2 - 1].flatten().tolist())))
    return out


@pytest.mark.parametrize("variant", ("form", "image", "form_deep"))
def test_inherited_resources_keep_no_original_of_what_a_zone_erased(variant, tmp_path):
    document.open_bytes(_pdf(variant), name=f"{variant}.pdf", discard=True)
    # precondition, read apart: the page inherits its resources, and draws what the zone covers
    with document.locked() as doc:
        page = doc[0]
        assert doc.xref_get_key(page.xref, "Resources")[0] == "null"
        if variant.startswith("form"):
            [word] = [pymupdf.Rect(w[:4]) for w in page.get_text("words") if w[4] == SECRET]
            zone = word + (-2, -2, 2, 2)
        else:
            assert _left_halves(doc) == [[0, 255]]  # stripes under the zone
            zone = LEFT_HALF
    structure.add_marks([{"page": 0, "rects": [list(zone)]}], document.info()["revision"])
    structure.apply_redactions(None, document.info()["revision"])
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        assert KEPT in out[0].get_text()
        if variant.startswith("form"):
            assert SECRET not in out[0].get_text()
            assert SECRET.encode() not in _decompressed(out), \
                "the saved file still holds the original Form XObject, named by the /Pages node"
        else:
            halves = _left_halves(out)
            assert halves and all(len(values) == 1 for values in halves), \
                f"an image of the saved file keeps the stripes under the zone: {halves}"
    finally:
        out.close()


def _two_pages(variant: str) -> bytes:
    """Two pages under one /Pages node, both reading its resources and both drawing the same
    form (or image): only the first is redacted, the second must show the same as before."""
    data = _pdf(variant)
    doc = pymupdf.open("pdf", data)
    second = doc.new_page(width=595, height=842)
    doc.xref_set_key(second.xref, "Resources", "null")
    doc.xref_set_key(second.xref, "Contents", doc.xref_get_key(doc[0].xref, "Contents")[1])
    out = doc.tobytes(garbage=3)
    doc.close()
    return out


def _pixels(doc: pymupdf.Document, n: int) -> bytes:
    return doc[n].get_pixmap(dpi=72, alpha=False).samples


@pytest.mark.parametrize("variant", ("form", "image"))
def test_another_page_of_the_node_draws_the_same_after_the_zone(variant, tmp_path):
    document.open_bytes(_two_pages(variant), name=f"{variant}2.pdf", discard=True)
    with document.locked() as doc:  # precondition: both pages inherit, and draw the same
        assert [doc.xref_get_key(doc[n].xref, "Resources")[0] for n in (0, 1)] == ["null", "null"]
        before = _pixels(doc, 1)
        assert before == _pixels(doc, 0)
        if variant == "form":
            [word] = [pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == SECRET]
            zone = word + (-2, -2, 2, 2)
        else:
            zone = LEFT_HALF
    structure.add_marks([{"page": 0, "rects": [list(zone)]}], document.info()["revision"])
    structure.apply_redactions(None, document.info()["revision"])
    with document.locked() as doc:
        assert _pixels(doc, 1) == before, "the page not redacted no longer draws the same"
        assert _pixels(doc, 0) != before
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        assert _pixels(out, 1) == before, "once saved, the page not redacted no longer draws the same"
        parent = int(out.xref_get_key(out[0].xref, "Parent")[1].split()[0])
        assert out.xref_get_key(parent, "Resources")[0] == "null", "the /Pages node still names resources"
        if variant == "form":
            assert SECRET not in out[0].get_text() and SECRET in out[1].get_text()
        else:
            assert sorted(len(v) for v in _left_halves(out)) == [1, 2]  # the erased copy, the original of page 2
    finally:
        out.close()
