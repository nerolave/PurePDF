"""Step 35, point 1 of the recipe: the scanned pages of a document, found without a gesture.

A scanned page: an image covers at least 80 % of it and it shows no text of its own (an
invisible OCR layer does not count, nor the few words « Corriger le scan » wrote over it:
point 10). The fix of 2026-11-25 stays true: visible text over an image is no scan.
"""

from __future__ import annotations

import time

import pymupdf
import pytest

from app.engine import document, ocr, scanedit
from fixtures import e05_pdfs, e35_pdfs


@pytest.fixture(autouse=True)
def closed():
    yield
    document.close()


def found(data: bytes) -> list:
    document.close()
    document.open_bytes(data, name="t.pdf")
    return scanedit.scanned()["pages"]


def page_with(image_rect=None, text=None, *, under=False, hidden=False, size=(300, 200)) -> bytes:
    """A page with an image (a grey picture) on ``image_rect`` and ``text`` written visible,
    invisible (``hidden``) or under the image (``under``: drawn before it)."""
    doc = pymupdf.open()
    page = doc.new_page(width=size[0], height=size[1])
    pix = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 60, 40), 0)
    pix.clear_with(230)

    def write():
        page.insert_text((30, 60), text, fontsize=14, render_mode=3 if hidden else 0)

    if text and under:
        write()
    if image_rect is not None:
        page.insert_image(pymupdf.Rect(image_rect), pixmap=pix, keep_proportion=False)
    if text and not under:
        write()
    return doc.tobytes()


def test_scan_alone_is_found():
    assert found(e05_pdfs.gray_png_pdf()) == [0]


def test_software_page_is_not_found():
    assert found(e05_pdfs.software_pdf()) == []


def test_visible_text_over_a_page_wide_image_is_no_scan():
    """A PDF written by Word with a picture behind its text (the fix of 2026-11-25)."""
    assert found(page_with((0, 0, 300, 200), "Un vrai texte")) == []


def test_invisible_layer_does_not_count():
    assert found(page_with((0, 0, 300, 200), "Lu par un OCR", hidden=True)) == [0]


def test_text_under_the_image_does_not_count():
    """A text layer drawn before the image of the scan is covered by it: not visible."""
    assert found(page_with((0, 0, 300, 200), "Sous l'image", under=True)) == [0]


def test_image_on_less_than_80_percent_is_no_scan():
    assert found(page_with((0, 0, 300, 150))) == []  # 75 %
    assert found(page_with((0, 0, 300, 170))) == [0]  # 85 %


def test_mixed_document_gives_its_scanned_pages():
    out = pymupdf.open()
    for data in (e05_pdfs.software_pdf(), e05_pdfs.gray_png_pdf(), e05_pdfs.software_pdf(),
                 e05_pdfs.beige_jpeg_pdf()):
        out.insert_pdf(pymupdf.open("pdf", data))
    assert found(out.tobytes()) == [1, 3]


def test_scan_retouched_by_corriger_le_scan_is_still_a_scan(monkeypatch):
    """Point 10: the word « Corriger le scan » wrote visible over the scan does not hide it."""
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    document.close()
    document.open_bytes(e35_pdfs.letter(300).data, name="l.pdf")
    ocr.recognise()
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "rendez-vous")
    point = [(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]
    ocr.fix(0, point, "réunion", document.info()["revision"])
    assert scanedit.scanned()["pages"] == [0]


def test_found_again_after_each_change():
    document.close()
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="g.pdf")
    first = scanedit.scanned()
    assert first["pages"] == [0] and first["revision"] == document.info()["revision"]
    document.apply("e35_text", lambda d: d[0].insert_text((20, 30), "Du texte visible partout " * 3, fontsize=30))
    assert scanedit.scanned()["pages"] == []


def test_a_hundred_pages_in_less_than_a_second():
    """Point 1: the finding of a PDF of 100 pages takes less than a second."""
    scan = pymupdf.open("pdf", e35_pdfs.letter(150).data)
    soft = pymupdf.open("pdf", e05_pdfs.software_pdf())
    out = pymupdf.open()
    for n in range(100):
        out.insert_pdf(scan if n % 2 else soft)
    document.close()
    document.open_bytes(out.tobytes(), name="cent.pdf")
    t0 = time.monotonic()
    pages = scanedit.scanned()["pages"]
    took = time.monotonic() - t0
    assert pages == list(range(1, 100, 2))
    assert took < 1.0, took


def test_samples_of_the_human_have_no_scanned_page():
    """Point 7: the Word PDF files of the human stay what the fix of 2026-11-25 made them."""
    paths = e35_pdfs.samples()
    if not paths:
        pytest.skip("echantillons/exemples-word absent (ignored by git)")
    for path in paths:
        with open(path, "rb") as fh:
            assert found(fh.read()) == [], path
