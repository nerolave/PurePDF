"""Step 65, point 6 (41 B04): a stamp or a drawing on a page whose resources are shared or inherited
leaves the other pages untouched.

Before the fix, ``overlay.insert_image`` and ``overlay.insert_drawing`` (and the text of step 03,
``overlay.insert_text``) drew through PyMuPDF straight into the resource dictionary the page uses:
when that dictionary is shared with other pages, or inherited from the page tree, PyMuPDF added the
image or the font to it, so every other page changed its key (``selection._page_key``: a scan
already read became to read again). Expected: the page drawn on gets a resource dictionary and a
/Contents of its own first (``structure.own_page_objects``), and no other page changes its key nor
its rendering.
"""

from __future__ import annotations

import base64
import hashlib

import pymupdf
import pytest

from app.engine import document, overlay, selection
from fixtures import e03_pdfs
from fixtures import e41_pdfs as F


def _three_pages(mode: str) -> bytes:
    """Three scanned pages whose /Resources is one object, held by each page (``shared``) or by
    the page tree only (``inherited``), as the probe of step 41 (``sonde_partage.py``) built them."""
    doc = pymupdf.open("pdf", F.scan_pdf(3, size=(300, 300)))
    images = [doc[n].get_images(full=True)[0][0] for n in range(doc.page_count)]
    res = doc.get_new_xref()
    doc.update_object(res, "<</XObject<<" + "".join(f"/Im{n} {x} 0 R" for n, x in enumerate(images)) + ">>>>")
    root = int(doc.xref_get_key(doc.pdf_catalog(), "Pages")[1].split()[0])
    for n in range(doc.page_count):
        page = doc[n]
        c = doc.get_new_xref()
        doc.update_object(c, "<<>>")
        doc.update_stream(c, f"q 300 0 0 300 0 0 cm /Im{n} Do Q".encode())
        doc.xref_set_key(page.xref, "Contents", f"{c} 0 R")
        doc.xref_set_key(page.xref, "Resources", f"{res} 0 R")
        if mode == "inherited":
            doc.update_object(page.xref, doc.xref_object(page.xref, compressed=True).replace(f"/Resources {res} 0 R", ""))
    if mode == "inherited":
        doc.xref_set_key(root, "Resources", f"{res} 0 R")
    data = doc.tobytes(garbage=1)
    doc.close()
    return data


def _seen() -> list:
    with document.locked() as doc:
        return [((selection._page_key(doc, n) or (None,))[0],
                 hashlib.sha1(doc[n].get_pixmap(dpi=36).samples).hexdigest()) for n in range(doc.page_count)]


def _text(doc):
    args = overlay.check_text(doc, 0, 40, 120, "Tampon", "helv", 14, "#c81e1e")
    return lambda d: overlay.insert_text(d, **args)


def _image(doc):
    held = overlay.load_image(e03_pdfs.png_alpha())
    args = overlay.check_image(doc, 0, [40, 150, 120, 190], held["id"])
    return lambda d: overlay.insert_image(d, **args)


def _drawing(doc):
    url = "data:image/png;base64," + base64.b64encode(e03_pdfs.png_alpha()).decode("ascii")
    args = overlay.check_drawing(doc, 0, [40, 200, 120, 240], url)
    return lambda d: overlay.insert_drawing(d, **args)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B05 carried: owning the resources breaks the decor of kept tests of step 42 (test_e42_appelants, test_e42_b03, test_e42_b04)")
@pytest.mark.parametrize(("mode", "gesture"), [("shared", _text), ("shared", _image), ("shared", _drawing),
                                               ("inherited", _image), ("inherited", _drawing)],
                         ids=["shared-text", "shared-stamp", "shared-drawing", "inherited-stamp", "inherited-drawing"])
def test_a_gesture_on_one_page_leaves_the_others_unchanged(mode, gesture):
    document.close()
    document.open_bytes(_three_pages(mode), name="partage.pdf")
    before = _seen()
    with document.locked() as doc:
        fn = gesture(doc)
        document.apply("add", fn, label="Ajout")
    after = _seen()
    assert after[0] != before[0], "the gesture drew nothing on page 0"
    assert after[1:] == before[1:], "another page changed its key or its rendering"
