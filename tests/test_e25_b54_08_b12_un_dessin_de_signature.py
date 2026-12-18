"""Step 25, B54 (08/B12): a signature drawing forged as an RGBA PNG opaque everywhere
is accepted as « fond transparent ».

Defect: POST /api/overlay/signature-drawing, with the token, of a PNG RGBA 50 x 20
white at alpha 255 everywhere is written: ``load_drawing`` of
``app/engine/overlay.py`` only checks that the image has an alpha channel. The
page always sends a transparent canvas, so only a forged request does this.

Expected: refusal ``not_transparent``, nothing written. Rule: the drawing must
hold at least one pixel that is not fully opaque, whatever its channels (RGBA,
grey with alpha).
"""

from __future__ import annotations

import base64

import pymupdf
import pytest

from app.engine import document
from app.engine.document import DocumentError
from app.routes import overlay as routes
from fixtures import e03_pdfs


def _data_url(pix: pymupdf.Pixmap) -> str:
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def _opaque(space) -> pymupdf.Pixmap:
    pix = pymupdf.Pixmap(space, pymupdf.IRect(0, 0, 50, 20), 1)
    pix.set_rect(pix.irect, (255,) * pix.n)  # white, alpha 255 everywhere
    return pix


def _drawn() -> pymupdf.Pixmap:
    """As the page sends it: a transparent canvas and one opaque stroke."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 20), 1)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(5, 8, 45, 12), (30, 60, 200, 255))
    return pix


def _body(pix) -> dict:
    return {"page": 0, "rect": [60, 620, 240, 695], "png": _data_url(pix)}


@pytest.mark.parametrize("space", [pymupdf.csRGB, pymupdf.csGRAY], ids=["rgba", "grey_alpha"])
def test_an_opaque_drawing_is_refused(space):
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    before = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        routes.add_signature_drawing(_body(_opaque(space)))
    assert err.value.code == "not_transparent"
    assert document.info()["revision"] == before


def test_the_drawing_of_the_page_is_still_taken():
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    before = document.info()["revision"]
    routes.add_signature_drawing(_body(_drawn()))
    assert document.info()["revision"] == before + 1
