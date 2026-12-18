"""Fix « OCR forcé » (2026-12-11): « Reconnaissance Textuelle du document (OCR) » reads every page.

Asked by the human on a PDF printed by « Microsoft Print to PDF »: each letter of the page was
drawn as a vector outline, no image and no text, and the OCR left the page (reason
"no_image"). The OCR now reads every page: a page without text gets the layer as before, a page
with text gets only the words the OCR reads where no text lies yet; the text already there is
kept as it was and never written twice.
"""

from __future__ import annotations

import os

import pymupdf
import pytest

from app.engine import document, ocr
from fixtures import e05_pdfs

TESS = e05_pdfs.tessdata_dir()
OUTLINED = ["Licence appliquée hier", "Invoice paid today"]


@pytest.fixture(autouse=True)
def _languages(monkeypatch):
    assert TESS is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(TESS))
    yield
    document.close()


def outlined_pdf() -> bytes:
    """A page whose letters are vector outlines only, as « Microsoft Print to PDF » writes them."""
    src = pymupdf.open()
    page = src.new_page(width=e05_pdfs.WIDTH, height=e05_pdfs.HEIGHT)
    page.insert_font(fontname="F0", fontfile=e05_pdfs.ARIAL)
    for i, line in enumerate(OUTLINED):
        page.insert_text((24, 50 + 40 * i), line, fontsize=16, fontname="F0")
    svg = page.get_svg_image(text_as_path=True)
    src.close()
    drawn = pymupdf.open("svg", svg.encode("utf-8"))
    data = drawn.convert_to_pdf()
    drawn.close()
    doc = pymupdf.open("pdf", data)
    assert doc[0].get_text().strip() == "" and not doc[0].get_images()
    assert len(doc[0].get_drawings()) > 10
    return e05_pdfs._save(doc)


def text_over_image_pdf() -> bytes:
    """The grey scan on the top of the page (no text yet), a line of a program under it."""
    return e05_pdfs.with_software_line(e05_pdfs.mixed_page_pdf())


def words(page: pymupdf.Page) -> list:
    return page.get_text().split()


def test_a_page_of_outlined_letters_gets_its_text():
    document.open_bytes(outlined_pdf(), name="outlined.pdf")
    r = ocr.recognise()
    assert r["recognised"] == [0] and r["words"] >= 6, r
    with document.locked() as doc:
        read = words(doc[0])
    for w in ["Licence", "hier", "Invoice", "paid", "today"]:
        assert w in read, read


def test_a_page_with_text_gets_only_the_new_words():
    document.open_bytes(text_over_image_pdf(), name="mixed.pdf")
    r = ocr.recognise()
    assert r["recognised"] == [0], r
    with document.locked() as doc:
        read = words(doc[0])
    for w in ["Facture", "Montant", "Invoice", "today"]:
        assert w in read, read
    # the line of the program is kept once, never written again by the OCR
    for w in e05_pdfs.MIXED_LINE.split():
        assert read.count(w) == 1, (w, read)


def test_a_second_reading_adds_nothing_and_changes_nothing():
    document.open_bytes(text_over_image_pdf(), name="mixed.pdf")
    ocr.recognise()
    with document.locked() as doc:
        data = doc.tobytes(no_new_id=True)
    rev = document.info()["revision"]
    r = ocr.recognise()
    assert r["recognised"] == [] and r["skipped"] == [{"page": 0, "reason": "text"}], r
    assert document.info()["revision"] == rev
    with document.locked() as doc:
        assert doc.tobytes(no_new_id=True) == data


def test_an_empty_page_is_left_with_its_reason():
    document.open_bytes(e05_pdfs.blank_pdf(), name="blank.pdf")
    r = ocr.recognise()
    assert r["recognised"] == [] and r["skipped"] == [{"page": 0, "reason": "empty"}], r
    assert not document.info()["modified"]
