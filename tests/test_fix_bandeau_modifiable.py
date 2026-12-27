"""The banner of the opening says whether a page is a scan, and the search of the scanned pages
which of them have their text recognised (2026-12-27): a recognised page stays an image."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, ocr, scanedit
from fixtures import e05_pdfs
from fixtures import e41_pdfs as F
from test_e84_moteur import _image, _nothing, _outlines, _pdf, _text


@pytest.fixture
def quick_ocr(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(ocr, "_ocr_words", lambda _p, _t: [(pymupdf.Rect(20, 20, 60, 32), "Total")])


def _small_image(page):
    page.insert_image(pymupdf.Rect(50, 50, 150, 150), pixmap=pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), False))


def _scans(pages: int) -> bytes:
    return F.scan_pdf(pages, size=(300, 424))


@pytest.mark.parametrize("data, propose, scan", [
    (_scans(2), True, True),
    (_pdf(_nothing, _small_image), True, False),
    (_pdf(_outlines), True, False),
    (_pdf(_nothing), False, False),
    (_pdf(_image, _text), False, False),
], ids=["scans", "small-image", "outlines", "blank", "partly-scanned"])
def test_the_opening_says_whether_a_page_is_a_scan(data, propose, scan):
    document.open_bytes(data, name="a.pdf")
    answer = ocr.opening()
    assert (answer["propose"], answer["scan"]) == (propose, scan)


def _whole() -> dict:
    for _ in range(100):
        got = scanedit.analysis(0)
        if got["done"] == got["total"]:
            return got
    raise AssertionError("the analysis did not end")


def test_a_recognised_page_stays_a_scan_and_is_told(quick_ocr):
    document.open_bytes(_scans(3), name="a.pdf")
    got = _whole()
    assert (got["pages"], got["read"]) == ([0, 1, 2], [])
    ocr.recognise([1])
    got = _whole()
    assert (got["pages"], got["read"]) == ([0, 1, 2], [1])
    ocr.recognise()
    got = _whole()
    assert (got["pages"], got["read"]) == ([0, 1, 2], [0, 1, 2])
