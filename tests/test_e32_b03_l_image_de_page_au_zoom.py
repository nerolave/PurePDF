"""Step 32, B03: the page image at ``zoom=nan`` was a 200 PNG that no reader opens.

``GET /api/document/page/0.png?zoom=nan`` (the page writes ``zoom.toFixed(4)``, so a NaN zoom
goes out as ``NaN``): ``render_png`` kept NaN through its clamp, MuPDF rendered an empty
pixmap (0 x 0), and ``png_bytes`` (step 32) wrote it as a PNG whose IHDR says width 0 and
height 0, served as ``200 image/png``. Before the step the encoder of MuPDF refused that
pixmap (an uncoded 500).

Expected: a zoom that is not a number is a coded refusal, ``DocumentError`` ``bad_request``
with the status 422, as ``zoom=abc`` already is; ``inf`` and ``-inf`` keep their bounded
image (the clamp to ``MAX_ZOOM`` and ``THUMB_MIN_ZOOM``). The category is closed in the
encoder: ``png_bytes`` never writes a PNG of zero width or height, whatever the pixmap.
"""

from __future__ import annotations

import http.client
import json

import pymupdf
import pytest

from app.engine import document


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=200, height=100)
    page.draw_rect(page.rect, color=None, fill=(1, 0, 0))
    return doc.tobytes()


def _get(server, path: str):
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=30)
    try:
        conn.request("GET", path, headers={"Host": f"127.0.0.1:{server.port}",
                                           "X-Editor-Token": server.token})
        reply = conn.getresponse()
        return reply.status, reply.getheader("Content-Type") or "", reply.read()
    finally:
        conn.close()


@pytest.mark.parametrize("zoom", ["nan", "NaN"])
def test_page_image_at_a_nan_zoom_is_a_coded_refusal_as_abc(make_server, zoom):
    server = make_server()
    document.open_bytes(_pdf(), name="rouge.pdf")
    revision = document.info()["revision"]

    # precondition: the same address at a finite zoom gives a PNG with the red page
    status, kind, body = _get(server, f"/api/document/page/0.png?zoom=1.0000&rev={revision}")
    assert status == 200 and kind.startswith("image/png"), (status, kind, body[:80])
    control = pymupdf.Pixmap(body)
    assert (control.width, control.height) == (200, 100)
    assert control.pixel(100, 50) == (255, 0, 0)

    # the reference: a zoom that is not a float at all
    status, _kind, body = _get(server, f"/api/document/page/0.png?zoom=abc&rev={revision}")
    assert status == 422 and json.loads(body)["error"] == "bad_request", (status, body[:120])

    status, kind, body = _get(server, f"/api/document/page/0.png?zoom={zoom}&rev={revision}")
    assert status == 422, (status, kind, body[8:33])
    assert json.loads(body)["error"] == "bad_request", body[:120]


@pytest.mark.parametrize("zoom, size", [("inf", (1600, 800)), ("-inf", (10, 5))])
def test_page_image_at_an_infinite_zoom_keeps_its_bounded_image(make_server, zoom, size):
    server = make_server()
    document.open_bytes(_pdf(), name="rouge.pdf")
    revision = document.info()["revision"]
    status, kind, body = _get(server, f"/api/document/page/0.png?zoom={zoom}&rev={revision}")
    assert status == 200 and kind.startswith("image/png"), (status, kind, body[:80])
    image = pymupdf.Pixmap(body)
    assert (image.width, image.height) == size


def test_render_png_refuses_a_nan_zoom_by_a_coded_error():
    document.open_bytes(_pdf(), name="rouge.pdf")
    with pytest.raises(document.DocumentError) as caught:
        document.render_png(0, float("nan"))
    assert (caught.value.code, caught.value.status) == ("bad_request", 422)


@pytest.mark.parametrize("colorspace, alpha", [("csGRAY", 0), ("csRGB", 0), ("csRGB", 1)])
@pytest.mark.parametrize("width, height", [(0, 0), (0, 3), (3, 0)])
def test_png_bytes_never_writes_an_image_of_zero_width_or_height(colorspace, alpha, width, height):
    pix = pymupdf.Pixmap(getattr(pymupdf, colorspace), pymupdf.IRect(0, 0, width, height), alpha)
    assert pix.width == width and pix.height == height  # precondition: the empty pixmap exists
    with pytest.raises(document.DocumentError) as caught:
        document.png_bytes(pix)
    assert caught.value.code == "empty_image"
