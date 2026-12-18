"""Step 35, recipe points 2, 8 and 10: on a scan already retouched by « Corriger le scan », the
paragraph of the corrected word is a paragraph of a scanned page, and « Modifier le paragraphe »
clicked on it must propose « Rendre le texte modifiable » or « Corriger le scan ».

Defect: the corrected word is visible text over the image; the analysis of richtext.py then marks
its paragraph ``scan: False`` (``_pure_scan``, B09) and richtext.js opens the edit zone at once,
with no question (before step 35 the same block was refused, ``richtext_scan_block``).
Expected: the question of point 2 (``#scanedit-propose``), as on any scanned page; the
conversion is proposed, never imposed (point 8). This test makes only the missing question
fall.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, ocr, scanedit
from fixtures import e05_pdfs, e35_pdfs


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    return make_page(server)


def retouched_letter() -> tuple[bytes, pymupdf.Rect]:
    """The letter recognised, « rendez-vous » corrected to « réunion » by « Corriger le scan »."""
    document.open_bytes(e35_pdfs.letter(300).data, name="prep.pdf")
    ocr.recognise()
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "rendez-vous")
    ocr.fix(0, [(w[0] + w[2]) / 2, (w[1] + w[3]) / 2], "réunion", document.info()["revision"])
    with document.locked() as doc:
        rect = next(pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == "réunion")
        data = document._snapshot(doc)
    document.close()
    return data, rect


def click_at(page, x, y):
    img = page.locator("#page-image")
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    scale = img.bounding_box()["width"] / width
    img.click(position={"x": x * scale, "y": y * scale})


def test_paragraph_of_a_corrected_word_on_a_scan_proposes_the_conversion(scan_page, ui):
    page = scan_page
    data, rect = retouched_letter()
    ui.open_bytes(page, "retouche.pdf", data)
    ui.wait_open(page, "retouche.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    # precondition, read apart: the page is still a scanned page (recipe vocabulary, point 10)
    assert scanedit.scanned()["pages"] == [0]
    ui.open_task(page, "Corriger")
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 1 page scannée.")
    ui.click_command(page, "Modifier le paragraphe")
    click_at(page, (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2)
    ask = page.locator("#scanedit-propose")
    expect(ask).to_be_visible(timeout=15000)
    expect(ask).to_contain_text("Cette page est un scan. Rendre son texte modifiable\u00a0?")
