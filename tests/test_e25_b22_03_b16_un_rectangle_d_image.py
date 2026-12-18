"""Step 25, B22 (03/B16): an inverted image rectangle is normalized and accepted.

Defect: POST /api/overlay/image with "rect": [100, 100, 50, 50] answers 200 and
the image is placed at the normalized rectangle: ``check_image`` of
``app/engine/overlay.py`` calls ``r.normalize()`` before checking it. The page
always sends x0 <= x1 and y0 <= y1 (``blockRect`` of ``overlay.js``), so only a
forged request carries an inverted rectangle.

Expected (property 5 of step 03): an inverted rectangle is refused
(``invalid_input``), nothing written. Category closed: the same rule for the
rectangle of the drawn signature (``check_drawing``), the other route that took
a rectangle through ``normalize()``.
"""

from __future__ import annotations

import base64

import pymupdf
import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError
from app.routes import overlay as routes
from fixtures import e03_pdfs

INVERTED = [[100, 100, 50, 50], [50, 100, 100, 50], [100, 50, 50, 100]]


def _png(alpha: int = 0) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), 1)
    pix.set_rect(pix.irect, (255, 255, 255, alpha))
    pix.set_rect(pymupdf.IRect(5, 8, 35, 12), (0, 0, 0, 255))
    return pix.tobytes("png")


def _refused(call, body) -> str:
    before = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        call(body)
    assert document.info()["revision"] == before  # nothing written
    return err.value.code


@pytest.mark.parametrize("rect", INVERTED)
def test_an_inverted_image_rectangle_is_refused(rect):
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    image = overlay.load_image(_png(255))["id"]
    assert _refused(routes.add_image, {"page": 0, "rect": rect, "image": image}) == "invalid_input"


@pytest.mark.parametrize("rect", INVERTED)
def test_an_inverted_drawing_rectangle_is_refused(rect):
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    png = "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")
    assert _refused(routes.add_signature_drawing, {"page": 0, "rect": rect, "png": png}) == "invalid_input"


def test_the_rectangle_the_page_sends_is_still_taken():
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    image = overlay.load_image(_png(255))["id"]
    routes.add_image({"page": 0, "rect": [50, 50, 100, 100], "image": image})
    with document.locked() as doc:
        assert [pymupdf.Rect(i["bbox"]) for i in doc[0].get_image_info()] == [pymupdf.Rect(50, 50, 100, 100)]
