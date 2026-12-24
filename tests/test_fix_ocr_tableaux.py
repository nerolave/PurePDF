"""Fix « OCR et tableaux » (2026-12-24): the recognition of the text reads a table as « Images vers PDF » does.

Asked by the human on a page printed by « Microsoft Print to PDF », whose letters and borders are
filled outlines. The recognition read the whole page at once, lines included, and lost the figures
alone in their cells; then no table was found: its lines are in no image, and ``find_tables`` lost them
among the outlines. The same page turned into an image gave its tables whole.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, ocr, selection
from fixtures import e05_pdfs
from fixtures.e91_pdfs import picture, scan
from fixtures.ocr_tableaux_pdfs import STEPS, TOP, XS, outlined, sheet


@pytest.fixture(autouse=True)
def _languages(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))
    yield
    document.close()


def recognised(data: bytes) -> tuple[list, list]:
    """The words of the page and its tables, once its text is recognised."""
    document.open_bytes(data, "page.pdf")
    assert ocr.recognise()["recognised"] == [0]
    with document.locked() as doc:
        words = doc[0].get_text().split()
    return words, selection.tables(0)["tables"]


def texts(table):
    return [[c and c["text"] for c in row] for row in table["rows"]]


@pytest.mark.parametrize("rotation", [0, 90])
def test_the_table_of_a_page_of_outlines(rotation):
    words, tables = recognised(outlined(rotation))
    assert [texts(t) for t in tables] == [STEPS]
    text = " ".join(words)  # found by a search, and copied in the order of the table
    assert " ".join(cell for row in STEPS for cell in row) in text
    box = pymupdf.Rect(tables[0]["bbox"])
    assert abs(box.x0 - XS[0]) < 3 and abs(box.y0 - TOP) < 3  # on the page as displayed


def test_the_table_of_a_scan():
    words, tables = recognised(scan(picture(sheet)))
    assert [texts(t) for t in tables] == [STEPS]
    assert words.count("Étape") == 1 and words.count("3") == 1  # no word written twice


def test_a_page_without_table_is_read_as_before():
    with pymupdf.open("pdf", outlined(table=False)) as doc:
        shot, tessdata = ocr._Shot(doc[0]), ocr._tessdata()
        assert ocr._ocr_words(shot, tessdata) == ocr._ocr_words(doc[0], tessdata)
        assert ocr._ocr_words(shot, tessdata)


def test_a_page_of_outlines_without_table_gets_none():
    _, tables = recognised(outlined(table=False))
    assert tables == []
