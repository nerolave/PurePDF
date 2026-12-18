"""Step 51, security pass t2: the thumbnail of a page (/Thumb) keeps what an applied mark erased.

Defect: a page that carries a thumbnail image (/Thumb, written by scanners and by some
producers) keeps it, untouched, after « Appliquer les caviardages » and « Enregistrer »:
the saved file still holds a picture of the page as it was, the secret word readable in it
under the zone. Expected (recipe point 3, pass property 1): what lies under an applied zone
is nowhere in the saved file, under any form; the thumbnail goes, or is blanked under the zone.
"""

from __future__ import annotations

import numpy as np
import pymupdf

from app.engine import document, structure

SECRET = "CONFIDENTIEL"
ZONE = pymupdf.Rect(60, 190, 420, 260)


def _page_with_thumbnail() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Bonjour", fontsize=14)
    page.insert_text((72, 240), SECRET, fontsize=40, fontname="helv")
    pix = page.get_pixmap(dpi=24, colorspace=pymupdf.csRGB)
    thumb = doc.get_new_xref()
    doc.update_object(thumb, f"<< /Type /XObject /Subtype /Image /Width {pix.width} /Height {pix.height}"
                             " /ColorSpace /DeviceRGB /BitsPerComponent 8 >>")
    doc.update_stream(thumb, pix.samples)
    doc.xref_set_key(page.xref, "Thumb", f"{thumb} 0 R")
    return doc.tobytes(garbage=3, deflate=True)


def _dark_in_zone_of_thumbnail(doc: pymupdf.Document) -> int:
    """Number of dark pixels of the thumbnail of page 0 inside ``ZONE``; 0 without thumbnail."""
    kind, value = doc.xref_get_key(doc[0].xref, "Thumb")
    if kind != "xref":
        return 0
    pix = pymupdf.Pixmap(doc, int(value.split()[0]))
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    sx, sy = pix.width / doc[0].rect.width, pix.height / doc[0].rect.height
    part = arr[int(ZONE.y0 * sy):int(ZONE.y1 * sy), int(ZONE.x0 * sx):int(ZONE.x1 * sx)]
    return int((part < 128).sum())


def _streams(doc: pymupdf.Document) -> bytes:
    """Every decompressed stream and every object source of ``doc``, lowered (hex strings
    of a content stream are matched by ``_holds``)."""
    out = b""
    for xref in range(1, doc.xref_length()):
        if doc.xref_is_stream(xref):
            out += doc.xref_stream(xref) or b""
        out += (doc.xref_object(xref) or "").encode("latin-1", "replace")
    return out.lower()


def _holds(raw: bytes, word: str) -> bool:
    """``word`` written in ``raw`` (lowered), as a literal string or as a hex string."""
    return word.lower().encode() in raw or word.encode().hex().encode() in raw


def test_the_thumbnail_of_the_page_no_longer_shows_what_the_zone_erased(tmp_path):
    data = _page_with_thumbnail()
    # precondition, read apart: the word is on the page and readable in its thumbnail
    before = pymupdf.open("pdf", data)
    assert SECRET in before[0].get_text()
    assert _holds(_streams(before), SECRET)  # and written in the file
    assert _dark_in_zone_of_thumbnail(before) > 200

    document.open_bytes(data, name="vignette.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [list(ZONE)]}], document.info()["revision"])
    structure.apply_redactions(None, document.info()["revision"])
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    assert SECRET not in out[0].get_text()  # the text itself is gone
    assert not _holds(_streams(out), SECRET), "the word stays in a stream or an object of the file"
    assert _holds(_streams(out), "Bonjour")  # the text out of the zone stays
    assert _dark_in_zone_of_thumbnail(out) == 0, \
        "the /Thumb of the saved page still shows the word under the applied zone"
