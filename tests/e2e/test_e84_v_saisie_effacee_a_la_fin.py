"""Step 84, validation: what the user is laying or typing while a text is read is erased, without a
word, when the reading ends.

The document answers during the reading, so a word, a paragraph or a signature can be opened and
filled in meanwhile; its « Remplacer » or « Valider » is refused (« attendez sa fin avant de modifier
le document »). The user waits, the reading ends, and the input leaves with the revision it was made
on: what was typed is neither in the document nor on the screen, and no message says so. Before the
step, a signature validated during the reading was written at its end, and the chosen word only
opened once the reading was over.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e04_selection as word
import test_e07_parcours as paragraph
import test_e84_avancement as base
from app.engine import document
from fixtures import e04_pdfs, e07_pdfs
from fixtures import e41_pdfs as F
from test_e84_avancement import RECOGNISE, slow_ocr  # noqa: F401

REFUSED = "attendez sa fin avant de modifier le document"


def _mixed(first: bytes) -> bytes:
    """One page of a program, then two scans."""
    doc = pymupdf.open("pdf", first)
    doc.insert_pdf(pymupdf.open("pdf", F.scan_pdf(2, size=(300, 424))))
    return doc.tobytes()


def _start(page, ui, data):
    ui.open_bytes(page, "mixte.pdf", _mixed(data))
    ui.wait_open(page, "mixte.pdf", 3)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.command(page, RECOGNISE).click()
    page.wait_for_function("window.EditorOcr.reading()")


def _word(page, ui):
    data = e04_pdfs.arial_subset_pdf()
    _start(page, ui, data)
    word.activate(page, ui=ui)
    word.click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    expect(field).to_have_value("Facture")
    field.fill("Avoir")
    field.press("Enter")
    return lambda: field.is_visible() and field.input_value() == "Avoir", "Avoir"


def _paragraph(page, ui):
    _start(page, ui, e07_pdfs.CASES["rapport"]["build"]())
    blocks = paragraph.analysis(page)["blocks"]
    paragraph.tool(page, "Modifier le paragraphe", ui=ui)
    paragraph.open_block(page, blocks[2])
    zone = paragraph.zone(page)
    expect(zone).to_be_visible()
    paragraph.select_all(page)
    page.keyboard.type("Un paragraphe que je viens de taper")
    page.keyboard.press("Control+Enter")
    return lambda: zone.count() == 1 and "viens de taper" in zone.inner_text(), "viens de taper"


def _signature(page, ui):
    _start(page, ui, e04_pdfs.arial_subset_pdf())
    dialog = ui.signature_tab(page, "Saisir son nom")
    name = dialog.get_by_label("Nom", exact=True)
    name.press_sequentially("Paul Tiers")
    name.press("Enter")
    block = page.locator(".e03-block")
    expect(block).to_be_visible()
    page.keyboard.press("Control+Enter")
    return lambda: block.count() == 1, "Paul Tiers"


@pytest.mark.parametrize("make", [_word, _paragraph, _signature], ids=["word", "paragraph", "signature"])
def test_what_is_being_typed_outlives_the_end_of_the_reading(make, monkeypatch, slow_ocr, make_page, server, ui):  # noqa: F811
    monkeypatch.setattr(base, "STEP", 4)
    page = make_page(server)
    kept, text = make(page, ui)
    messages = page.locator("#messages > .message")
    expect(messages.filter(has_text=REFUSED)).to_have_count(1)
    assert page.evaluate("window.EditorOcr.reading()"), "precondition: the reading is over already"
    assert kept(), "precondition: the input left at the refusal"
    expect(messages.filter(has_text="3 pages reconnues")).to_have_count(1, timeout=40000)
    page.wait_for_timeout(1000)
    with document.locked() as doc:
        written = text in doc[0].get_text()
    said = [m for m in messages.all_inner_texts() if REFUSED not in m and "reconnu" not in m and "ouvert" not in m]
    assert kept() or written, f"{text!r} is neither on the screen nor in the document, and nothing says it: {said}"
    if written:
        return
    # and it is still for this document: validated now, it is written
    if make is _word:
        page.get_by_label("Nouveau texte").press("Enter")
    else:
        if make is _paragraph:
            paragraph.zone(page).focus()
        page.keyboard.press("Control+Enter")
    for _ in range(50):
        with document.locked() as doc:
            now = doc[0].get_text()
        if text in now:
            break
        page.wait_for_timeout(200)
    assert text in now, messages.all_inner_texts()
