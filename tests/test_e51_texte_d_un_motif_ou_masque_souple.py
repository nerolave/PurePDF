"""Step 51, security pass of the closing: text painted by a tiling pattern or by a soft mask
group under an applied zone stays in the saved file.

Defect: a page paints a word through a tiling pattern (the word is in the content of the
pattern cell) or through the luminosity soft mask of an ExtGState (the word is in the /G
group of the mask). « Chercher et masquer » finds the word (``get_text`` reads it on the
page), « Marquer la sélection » covers it, « Appliquer les caviardages » then « Enregistrer »:
the saved page still gave the word to ``get_text`` and the stream of the pattern or of the
group still held it, under a black rectangle. ``textedit.erase`` (``page.apply_redactions``
of MuPDF) filters the page content and its Form XObjects, never a pattern cell nor a soft
mask group.

Expected (recipe, point 3, and the honest issue the arbiter set for B14 when the engine
cannot filter the cell or the group): « Appliquer » applies nothing. ``apply_redactions``
reads the page again and, a covered character still being readable, raises
``OperationFailed`` with no word in its message; the document is as before (the mark still
pending, the word still in the file and still found by the search), so the page shows the
message of B12, and nothing claims the word gone.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

SECRET = "SECRETXQZ"
KEPT = "KEEPMEXQZ"


def _stream(doc: pymupdf.Document, head: str, data: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    doc.update_stream(xref, data)
    return xref


def _pdf(variant: str) -> bytes:
    """One page: the secret word painted through ``variant`` ("pattern" or "softmask") near
    the top, the kept word plain lower down."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    kept = f"BT /F1 14 Tf 72 300 Td ({KEPT}) Tj ET".encode()
    if variant == "pattern":
        cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 300 40]"
                            f" /XStep 300 /YStep 40 /Matrix [1 0 0 1 72 590] /Resources << /Font << /F1 {font} 0 R >> >> >>",
                       f"BT /F1 14 Tf 2 12 Td ({SECRET}) Tj ET".encode())
        resources = f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {cell} 0 R >> >>"
        content = b"q /Pattern cs /P1 scn 72 590 300 40 re f Q " + kept
    else:
        group = _stream(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Group << /S /Transparency"
                             f" /CS /DeviceGray >> /Resources << /Font << /F1 {font} 0 R >> >> >>",
                        f"1 g BT /F1 14 Tf 72 600 Td ({SECRET}) Tj ET".encode())
        gs = doc.get_new_xref()
        doc.update_object(gs, f"<< /Type /ExtGState /SMask << /S /Luminosity /G {group} 0 R >> >>")
        resources = f"<< /Font << /F1 {font} 0 R >> /ExtGState << /GS1 {gs} 0 R >> >>"
        content = b"q /GS1 gs 0 0 1 rg 60 590 220 30 re f Q " + kept
    doc.xref_set_key(page.xref, "Resources", resources)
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


@pytest.mark.parametrize("variant", ("pattern", "softmask"))
def test_text_of_a_pattern_or_of_a_soft_mask_under_a_zone_fails_the_application_in_full(variant, tmp_path):
    document.open_bytes(_pdf(variant), name=f"{variant}.pdf", discard=True)
    # precondition, read apart: the page shows the word to the extraction, and its stream holds it
    with document.locked() as doc:
        assert SECRET in doc[0].get_text() and KEPT in doc[0].get_text()
        assert SECRET.encode() in _decompressed(doc)
    found = structure.find([], SECRET)
    [occurrence] = found["occurrences"]
    structure.add_marks([{"page": 0, "rects": occurrence["rects"]}], found["revision"], "selection")
    with document.locked() as doc:
        before = _decompressed(doc)
    label = document.info()["undo_label"]
    with pytest.raises(document.OperationFailed) as failed:
        structure.apply_redactions(None, document.info()["revision"])
    # no value covered in the message, nor in its cause
    for text in (str(failed.value), failed.value.detail, str(failed.value.__cause__)):
        assert SECRET not in text
    # nothing applied: the document is the one before, the mark still pending, nothing undone
    with document.locked() as doc:
        assert _decompressed(doc) == before, f"the failed application changed the document ({variant})"
        assert SECRET in doc[0].get_text() and KEPT in doc[0].get_text()
    assert document.info()["undo_label"] == label
    [mark] = structure.marks()["marks"]
    assert mark["page"] == 0
    # the word is still announced readable: the search finds it again
    assert len(structure.find([], SECRET)["occurrences"]) == 1
    # and a save keeps it, under a zone still pending, never under a black rectangle that would claim it gone
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        assert SECRET in out[0].get_text()
        assert len(list(out[0].annots(types=[pymupdf.PDF_ANNOT_REDACT]))) == 1
    finally:
        out.close()


def test_a_neighbour_whose_box_grazes_the_zone_does_not_fail_the_application(tmp_path):
    """The check of B14 takes a character as MuPDF does (its box shrunk by a tenth on each
    side must overlap the zone): a neighbour whose box only grazes the zone is kept by the
    redaction, and must not make the application fail."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 300), f"{SECRET} {KEPT}", fontsize=14, fontname="helv")
    data = doc.tobytes()
    doc.close()
    document.open_bytes(data, name="graze.pdf", discard=True)
    with document.locked() as doc:
        chars = [c for b in doc[0].get_text("rawdict")["blocks"] for line in b["lines"]
                 for s in line["spans"] for c in s["chars"]]
        [word] = [pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == SECRET]
        first_kept = pymupdf.Rect(chars[len(SECRET) + 1]["bbox"])
    # precondition: the zone overlaps the box of the K of KEEPMEXQZ, by less than a tenth of it
    zone = pymupdf.Rect(word.x0, word.y0, first_kept.x0 + first_kept.width * 0.05, word.y1)
    assert zone.intersects(first_kept)
    structure.add_marks([{"page": 0, "rects": [list(zone)]}], document.info()["revision"])
    structure.apply_redactions(None, document.info()["revision"])
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        assert SECRET not in out[0].get_text() and KEPT in out[0].get_text()
    finally:
        out.close()
