"""Step 84, validation: the text being typed in a field of « Formulaire » when a reading ends is lost.

A reading that succeeds now replaces the document object, so its ``doc_token`` changes: the panel takes
the same document for another one (« Le document a changé entre-temps : saisissez de nouveau le champ »)
and drops the text. Before the step the token stayed and the text was carried over.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e29_b02_reponse_tardive_garde_le_choix as prepare
import test_e84_avancement as base
from app.engine import document
from fixtures import e41_pdfs as F
from test_e84_avancement import slow_ocr  # noqa: F401


def _form_scan() -> bytes:
    doc = pymupdf.open("pdf", F.scan_pdf(2, size=(300, 424)))
    field = pymupdf.Widget()
    field.field_name, field.field_type, field.field_value = "nom", pymupdf.PDF_WIDGET_TYPE_TEXT, ""
    field.rect = pymupdf.Rect(20, 300, 220, 325)
    doc[0].add_widget(field)
    return doc.tobytes()


@pytest.mark.parametrize("part", ["Remplir", "Préparer"])
def test_the_text_being_typed_in_a_field_is_kept(part, monkeypatch, slow_ocr, make_page, server, ui):  # noqa: F811
    monkeypatch.setattr(base, "STEP", 3)
    page = make_page(server)
    ui.open_bytes(page, "formulaire.pdf", _form_scan())
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    if part == "Préparer":
        page.locator(prepare.MODE).get_by_role("button", name=part, exact=True).click()
        prepare._click_box(page, "nom")
        control = page.locator(prepare.PROPS).get_by_label("Nom", exact=True)
    else:
        control = page.locator("#panel-form").get_by_label("nom", exact=True)
    expect(control).to_be_visible()
    # « Reconnaître le texte » of the proposal: the task « Formulaire » stays in view
    page.locator("#e84-proposal").get_by_role("button", name="Reconnaître le texte", exact=True).click()
    page.wait_for_function("window.EditorOcr.reading()")
    control.click()
    page.keyboard.press("Control+a")
    page.keyboard.type("Jeanne Martin")
    assert control.input_value() == "Jeanne Martin" and page.evaluate("window.EditorOcr.reading()"), "precondition"
    expect(page.locator(".message.success").last).to_have_text("2 pages reconnues (1, 2).", timeout=20000)
    page.wait_for_timeout(1000)
    messages = page.locator("#messages > .message").all_inner_texts()
    assert control.input_value() == "Jeanne Martin", f"the text typed is lost: {messages}"
    page.keyboard.press("Tab")
    page.wait_for_timeout(800)
    with document.locked() as doc:
        field = next(doc[0].widgets())
        assert "Jeanne Martin" in (field.field_name, field.field_value)
