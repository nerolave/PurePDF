"""Step 32, points 6 and 8 of the recipe: the page image encoded off the document lock.

``document.render_png`` renders the page under the lock, then writes the PNG after it
by ``zlib`` (``document.png_bytes``). The pixels read back are those of the encoder of
MuPDF (``pix.tobytes("png")``) for every kind of page and pixmap; the encoding runs with
the lock free; closing or replacing the document meanwhile gives the image asked, of
the document asked, and a coded ``DocumentError`` afterwards, never a crash.
"""

from __future__ import annotations

import threading
import types
import zlib

import pymupdf
import pytest

from app.engine import document
from fixtures import e01_pdfs, e05_pdfs

ZOOMS = (document.THUMB_MIN_ZOOM, 0.37, 1.0, 1.5, 2.3)


@pytest.fixture(autouse=True)
def _closed():
    document.close()
    yield
    document.close()


def _colour_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=200)
    for i, colour in enumerate([(1, 0, 0), (0, 0.6, 0.2), (0.1, 0.2, 0.9), (0.9, 0.8, 0.1)]):
        page.draw_rect(pymupdf.Rect(10 + 70 * i, 20, 70 + 70 * i, 180), color=None, fill=colour)
    page.insert_text((20, 100), "Couleur", fontsize=20, color=(1, 1, 1))
    return doc.tobytes()


def _transparent_pdf() -> bytes:
    """A page with text under an RGBA image whose alpha goes from 0 to 255."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 64, 40), 1)
    for x in range(64):
        for y in range(40):
            pix.set_pixel(x, y, (200, 30 + 3 * y, 4 * x, 4 * x))
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=200)
    page.insert_text((20, 100), "Sous l'image", fontsize=24)
    page.insert_image(pymupdf.Rect(10, 40, 250, 190), stream=pix.tobytes("png"))
    return doc.tobytes()


PAGES = {
    "text": lambda: e01_pdfs.multi_page_pdf(),
    "grey_scan": e05_pdfs.gray_png_pdf,
    "colour": _colour_pdf,
    "transparent_image": _transparent_pdf,
}


def _pixels(png: bytes) -> tuple:
    pix = pymupdf.Pixmap(png)
    return pix.width, pix.height, pix.n, pix.alpha, pix.samples


def _mupdf(page_no: int, zoom: float) -> bytes:
    with document.locked() as doc:
        return doc[page_no].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")


@pytest.mark.parametrize("zoom", ZOOMS)
@pytest.mark.parametrize("name", list(PAGES))
def test_render_png_reads_back_as_the_png_of_mupdf(name, zoom):
    document.open_bytes(PAGES[name](), name=f"{name}.pdf")
    png = document.render_png(0, zoom)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert _pixels(png) == _pixels(_mupdf(0, zoom))


@pytest.mark.parametrize("colorspace, alpha", [(pymupdf.csGRAY, 0), (pymupdf.csGRAY, 1),
                                               (pymupdf.csRGB, 0), (pymupdf.csRGB, 1)])
def test_png_bytes_writes_each_pixmap_kind_by_its_stride(colorspace, alpha):
    doc = pymupdf.open(stream=_transparent_pdf())
    pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(0.41, 0.41), colorspace=colorspace, alpha=alpha)
    assert pix.width % 4 and pix.stride >= pix.width * pix.n  # an odd width
    assert _pixels(document.png_bytes(pix)) == _pixels(pix.tobytes("png"))


def _spy_zlib(monkeypatch, during):
    """``document.zlib`` whose ``compress`` runs ``during()`` in another thread first."""
    seen = {"calls": 0}

    def compress(data, level=-1):
        seen["calls"] += 1
        done = {}
        worker = threading.Thread(target=lambda: done.update(during()), daemon=True)
        worker.start()
        worker.join(15)
        assert not worker.is_alive(), "the other thread waits for the lock of the document"
        seen.update(done)
        return zlib.compress(data, level)

    monkeypatch.setattr(document, "zlib", types.SimpleNamespace(compress=compress, crc32=zlib.crc32),
                        raising=False)
    return seen


def test_the_png_is_encoded_with_the_lock_free(monkeypatch):
    document.open_bytes(PAGES["grey_scan"](), name="scan.pdf")

    def take_lock():
        got = document._lock.acquire(timeout=5)
        if got:
            document._lock.release()
        return {"lock_free": got}

    seen = _spy_zlib(monkeypatch, take_lock)
    document.render_png(0, 1.5)
    assert seen["calls"] == 1 and seen["lock_free"] is True, seen


@pytest.mark.parametrize("change", ["close", "replace"])
def test_closing_or_replacing_during_the_encoding(monkeypatch, change):
    document.open_bytes(PAGES["colour"](), name="colour.pdf")
    expected = _pixels(_mupdf(0, 1.0))
    revision = document.info()["revision"]

    def other():
        if change == "close":
            document.close()
        else:
            document.open_bytes(PAGES["text"](), name="other.pdf")
        return {"changed": True}

    seen = _spy_zlib(monkeypatch, other)
    png = document.render_png(0, 1.0, revision=revision)
    assert seen.get("changed") is True, seen
    # the image of the document asked, never the one opened meanwhile
    assert _pixels(png) == expected
    with pytest.raises(document.DocumentError) as error:
        document.render_png(0, 1.0, revision=revision)
    assert error.value.code == ("no_document" if change == "close" else "stale_revision")
