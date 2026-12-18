"""Step 51, security pass of the closing: a Form XObject drawn under an applied zone keeps its
/PieceInfo and its /Metadata in the saved file.

Defect: the page draws its text through a Form XObject (an artwork placed from Illustrator,
an imported page) that carries, as ISO 32000 14.5 and 14.3.2 allow on a form, the private
data of its producer (/PieceInfo, Illustrator keeps the whole artwork there) and its own XMP
(/Metadata, whose xmp:Thumbnails is a picture of the artwork). A zone is posed over a word of
the form, « Appliquer les caviardages » then « Enregistrer »: the copy of the form that MuPDF
writes without the word keeps both keys, so the private data still holds the word and the
XMP its thumbnail. B07 drops these copies from the page and from its images, not from the
forms the page paints.

Expected (recipe, point 3, and the rule of B07): once applied and saved, no derived copy of
what the zone covers stays in the file.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

SECRET = "SECRETXQZ"
KEPT = "KEEPMEXQZ"
THUMB = "VGh1bWJuYWlsWFFa"  # stands for the base64 picture of the artwork


def _stream(doc: pymupdf.Document, head: str, data: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    doc.update_stream(xref, data)
    return xref


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    private = _stream(doc, "<<>>", f"%AI12_CompressedData artwork: 0 To ({SECRET}) Tx ({KEPT}) Tx".encode())
    xmp = _stream(doc, "<< /Type /Metadata /Subtype /XML >>", (
        "<x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>"
        "<rdf:Description xmlns:xmp='http://ns.adobe.com/xap/1.0/' xmlns:xmpGImg='http://ns.adobe.com/xap/1.0/g/img/'>"
        "<xmp:Thumbnails><rdf:Alt><rdf:li><xmpGImg:image>" + THUMB + "</xmpGImg:image></rdf:li></rdf:Alt>"
        "</xmp:Thumbnails></rdf:Description></rdf:RDF></x:xmpmeta>").encode())
    form = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 595 842]"
                        f" /Resources << /Font << /F1 {font} 0 R >> >>"
                        f" /PieceInfo << /Illustrator << /LastModified (D:20261130) /Private << /AIPrivateData1 {private} 0 R >> >> >>"
                        f" /Metadata {xmp} 0 R >>",
                   f"BT /F1 14 Tf 72 600 Td ({SECRET}) Tj ET BT /F1 14 Tf 72 300 Td ({KEPT}) Tj ET".encode())
    doc.xref_set_key(page.xref, "Resources", f"<< /XObject << /Fm1 {form} 0 R >> >>")
    doc.xref_set_key(page.xref, "Contents", f"{_stream(doc, '<<>>', b'q /Fm1 Do Q')} 0 R")
    data = doc.tobytes(garbage=3)
    doc.close()
    return data


def _streams(doc: pymupdf.Document) -> bytes:
    out = b""
    for xref in range(1, doc.xref_length()):
        if doc.xref_is_stream(xref):
            out += doc.xref_stream(xref) or b""
    return out


@pytest.mark.parametrize("copy", ("PieceInfo", "Metadata"))
def test_a_form_under_an_applied_zone_keeps_no_private_copy(copy, tmp_path):
    document.open_bytes(_pdf(), name="form.pdf", discard=True)
    # precondition, read apart: the word is drawn by the form, and the form carries both copies
    with document.locked() as doc:
        page = doc[0]
        [word] = [pymupdf.Rect(w[:4]) for w in page.get_text("words") if w[4] == SECRET]
        [form] = [x[0] for x in page.get_xobjects()]
        assert doc.xref_get_key(form, "PieceInfo")[0] == "dict"
        assert doc.xref_get_key(form, "Metadata")[0] == "xref"
        raw = _streams(doc)
        assert SECRET.encode() in raw and THUMB.encode() in raw
    structure.add_marks([{"page": 0, "rects": [list(word + (-2, -2, 2, 2))]}], document.info()["revision"])
    structure.apply_redactions(None, document.info()["revision"])
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        assert SECRET not in out[0].get_text() and KEPT in out[0].get_text()
        raw = _streams(out)
        if copy == "PieceInfo":
            assert SECRET.encode() not in raw, \
                "the private data (/PieceInfo) of the form drawn under the zone still holds the word"
        else:
            assert THUMB.encode() not in raw, \
                "the XMP (/Metadata) of the form drawn under the zone still holds its thumbnail"
    finally:
        out.close()


PRIVATE = "PRIVATEXQZ"  # what the private data of the object painted holds


def _deep_pdf(holder: str) -> bytes:
    """One page: the secret word plain at the top, and an object painted lower down whose
    /PieceInfo and /Metadata hold ``PRIVATE``: ``holder`` is a form inside a form, an image,
    the cell of a tiling pattern or the group of a soft mask, as B16 asks of everything the
    redacted page paints, at any depth."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    private = _stream(doc, "<<>>", f"%private {PRIVATE}".encode())
    xmp = _stream(doc, "<< /Type /Metadata /Subtype /XML >>", f"<x:xmpmeta>{PRIVATE}</x:xmpmeta>".encode())
    copies = f" /PieceInfo << /App << /Private {private} 0 R >> >> /Metadata {xmp} 0 R"
    resources = f"/Font << /F1 {font} 0 R >>"
    if holder == "nested_form":
        inner = _stream(doc, f"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842]{copies} >>",
                        b"0 0 1 rg 72 100 50 20 re f")
        outer = _stream(doc, f"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842]"
                             f" /Resources << /XObject << /Fm2 {inner} 0 R >> >> >>", b"q /Fm2 Do Q")
        resources += f" /XObject << /Fm1 {outer} 0 R >>"
        drawn = b"q /Fm1 Do Q"
    elif holder == "image":
        image = _stream(doc, "<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray"
                             f" /BitsPerComponent 8{copies} >>", bytes([0, 255, 255, 0]))
        resources += f" /XObject << /Im1 {image} 0 R >>"
        drawn = b"q 40 0 0 40 72 100 cm /Im1 Do Q"
    elif holder == "pattern":
        cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 10 10]"
                            f" /XStep 10 /YStep 10{copies} >>", b"0 0 1 rg 0 0 5 5 re f")
        resources += f" /Pattern << /P1 {cell} 0 R >>"
        drawn = b"q /Pattern cs /P1 scn 72 100 50 20 re f Q"
    else:  # softmask_group
        group = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Group << /S /Transparency"
                             f" /CS /DeviceGray >>{copies} >>", b"1 g 72 100 50 20 re f")
        resources += f" /ExtGState << /GS1 << /Type /ExtGState /SMask << /S /Luminosity /G {group} 0 R >> >> >>"
        drawn = b"q /GS1 gs 0 0 1 rg 72 100 50 20 re f Q"
    content = f"BT /F1 14 Tf 72 600 Td ({SECRET}) Tj ET BT /F1 14 Tf 72 300 Td ({KEPT}) Tj ET ".encode() + drawn
    doc.xref_set_key(page.xref, "Resources", f"<< {resources} >>")
    doc.xref_set_key(page.xref, "Contents", f"{_stream(doc, '<<>>', content)} 0 R")
    data = doc.tobytes(garbage=3)
    doc.close()
    return data


@pytest.mark.parametrize("holder", ("nested_form", "image", "pattern", "softmask_group"))
def test_everything_the_redacted_page_paints_keeps_no_private_copy(holder, tmp_path):
    document.open_bytes(_deep_pdf(holder), name=f"{holder}.pdf", discard=True)
    with document.locked() as doc:  # precondition, read apart: the copies are in the file
        page = doc[0]
        [word] = [pymupdf.Rect(w[:4]) for w in page.get_text("words") if w[4] == SECRET]
        assert PRIVATE.encode() in _streams(doc)
    structure.add_marks([{"page": 0, "rects": [list(word + (-2, -2, 2, 2))]}], document.info()["revision"])
    structure.apply_redactions(None, document.info()["revision"])
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        assert SECRET not in out[0].get_text() and KEPT in out[0].get_text()
        assert PRIVATE.encode() not in _streams(out), \
            f"the /PieceInfo or /Metadata of the {holder} the redacted page paints stays in the file"
    finally:
        out.close()
