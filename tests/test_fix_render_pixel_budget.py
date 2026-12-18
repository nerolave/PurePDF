"""Review of 2026-11-29, finding 11: the image of a page has a pixel budget. A page too large
for the zoom asked is rendered at a lower zoom, never refused; a page under the budget is
rendered exactly as before."""

from __future__ import annotations

import struct

import pymupdf
import pytest

from app.engine import document

A0 = (2384, 3370)
A4 = (595, 842)
BUDGET = 100_000_000


def _blank(width: float, height: float, rotation: int = 0) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=width, height=height)
    page.insert_text((72, 100), "plan", fontsize=24)
    if rotation:
        page.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data


def _size(png: bytes) -> tuple[int, int]:
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", png[16:24])


@pytest.fixture
def asked(monkeypatch):
    """The matrices asked of MuPDF, each answered by a pixmap of 2 x 2 pixels: the zoom
    used is read without allocating the image."""
    seen = []

    def fake(self, matrix=None, **kwargs):
        seen.append((self.rect.width, self.rect.height, pymupdf.Matrix(matrix)))
        return pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 2, 2), False)

    monkeypatch.setattr(pymupdf.Page, "get_pixmap", fake)
    return seen


@pytest.mark.parametrize("rotation", [0, 90])
def test_an_a0_page_at_the_maximum_zoom_stays_under_the_budget(asked, rotation):
    document.open_bytes(_blank(*A0, rotation=rotation))
    document.render_png(0, 8)
    width, height, matrix = asked[-1]
    assert matrix.a == matrix.d and matrix.b == matrix.c == 0
    assert 0 < matrix.a < 8
    pixels = width * matrix.a * height * matrix.d
    # lowered to the budget, not further: at least 99 % of it is used
    assert 0.99 * BUDGET <= pixels <= BUDGET


def test_the_largest_page_of_a_pdf_stays_under_the_budget(asked):
    document.open_bytes(_blank(14400, 14400))
    document.render_png(0, 8)
    width, height, matrix = asked[-1]
    assert document.THUMB_MIN_ZOOM <= matrix.a < 1
    assert width * matrix.a * height * matrix.d <= BUDGET


@pytest.mark.parametrize("zoom", [0.05, 0.2, 1, 2.5, 8, 50])
def test_an_a4_page_keeps_the_zoom_asked_up_to_the_maximum(asked, zoom):
    document.open_bytes(_blank(*A4))
    document.render_png(0, zoom)
    assert asked[-1][2].a == min(zoom, document.MAX_ZOOM)


def test_an_a3_page_at_the_maximum_zoom_keeps_it(asked):
    document.open_bytes(_blank(842, 1191))
    document.render_png(0, 8)
    assert asked[-1][2].a == 8


def test_an_a4_page_at_the_maximum_zoom_is_the_same_bytes_as_a_direct_rendering():
    data = _blank(*A4)
    document.open_bytes(data)
    png = document.render_png(0, document.MAX_ZOOM)
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        direct = document.png_bytes(doc[0].get_pixmap(matrix=pymupdf.Matrix(8, 8), alpha=False))
    assert png == direct
    assert _size(png) == (4760, 6736)


def test_the_image_really_written_holds_at_most_the_budget(monkeypatch):
    # a real rendering, with a budget small enough to stay light: one million pixels
    monkeypatch.setattr(document, "MAX_PIXELS", 1_000_000, raising=False)
    document.open_bytes(_blank(*A0))
    width, height = _size(document.render_png(0, 8))
    assert 0.98 * 1_000_000 <= width * height <= 1_000_000
    # the proportions of the page are kept
    assert abs(width / height - A0[0] / A0[1]) < 0.01
