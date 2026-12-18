"""Step 41, found by the validator: on a scan whose pages inherit their /MediaBox from the page
tree, deleting another page or moving pages reads every page again by the OCR.

``pages.delete`` and ``pages.move`` go through ``Document.select``, which copies the inherited
items of every kept page into its own dictionary (``/MediaBox [...]`` added to each page). The
image of no kept page changes, but the image key of ``selection._page_keys`` is made of the keys
of the page dictionary as they are written, so every key changes and every read is lost.

Expected (recette 41, point 1): after the deletion of another page or a move of pages, a page
whose image is unchanged is no page to read, its layer gives the same words, and no OCR starts
for it. A PDF whose pages inherit their /MediaBox from /Pages is a valid PDF (an inherited /Rotate
does not show it: ``ocr._needs_ocr`` already writes it into each page at the first ``scans()``).
"""

from __future__ import annotations

import hashlib

import pymupdf
import pytest

from app.engine import document, ocr, pages, selection
from fixtures import e41_pdfs as F
from test_e41_lecture_gardee import SMALL, _open, _read_all, _words, reads  # noqa: F401 (fixture)


def _inheriting() -> bytes:
    """The six scanned pages of ``F.scan_pdf``, their /MediaBox written once on the root /Pages
    node instead of on each page (their /Rotate 0 left out too)."""
    doc = pymupdf.open("pdf", F.scan_pdf(6, size=SMALL))
    root = int(doc.xref_get_key(doc.pdf_catalog(), "Pages")[1].split()[0])
    xrefs = [doc.page_xref(n) for n in range(doc.page_count)]
    box = doc.xref_get_key(xrefs[0], "MediaBox")[1]
    for x in xrefs:
        text = doc.xref_object(x, compressed=True)
        text = text.replace("/MediaBox" + box, "").replace("/MediaBox " + box, "")
        doc.update_object(x, text.replace("/Rotate 0", ""))
    doc.xref_set_key(root, "MediaBox", box)
    data = doc.tobytes()
    doc.close()
    return data


def _images() -> list[str]:
    """A digest of what the OCR reads of each page: rendered at ocr.DPI, grey, no annotations."""
    with document.locked() as doc:
        out = []
        for page in doc:
            pix = page.get_pixmap(dpi=ocr.DPI, colorspace=pymupdf.csGRAY, alpha=False, annots=False)
            out.append(hashlib.sha1(pix.samples).hexdigest())
        return out


def _delete():
    pages.delete([1])
    return [0, 2, 3, 4, 5]


def _move():
    pages.move([4, 5], 0)
    return [4, 5, 0, 1, 2, 3]


@pytest.mark.parametrize("operation", ["delete", "move"])
def test_an_inherited_mediabox_keeps_the_reads_through_a_delete_or_a_move(reads, operation):
    _open(_inheriting())
    with document.locked() as doc:  # the decor: the box lies on /Pages only, every page inherits it
        assert all("MediaBox" not in doc.xref_get_keys(doc.page_xref(n)) for n in range(doc.page_count))
        assert all(tuple(p.mediabox) == (0, 0) + SMALL for p in doc)
    _read_all()
    assert len(reads) == 6
    before_images = _images()
    before = [_words(n) for n in range(6)]
    assert len(set(before_images)) == 6 and len({tuple(w) for w in before}) == 6

    order = {"delete": _delete, "move": _move}[operation]()

    # precondition, read apart from the selection: no kept page has another image now
    assert _images() == [before_images[old] for old in order]
    assert selection.scans()["pages"] == []
    assert [selection.layer(n)["scan"] for n in range(len(order))] == ["read"] * len(order)
    assert [_words(n) for n in range(len(order))] == [before[old] for old in order]
    assert len(reads) == 6
