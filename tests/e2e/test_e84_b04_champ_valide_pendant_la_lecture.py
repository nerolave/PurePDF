"""Step 84, B04 (review): a value of the form left (Tab) while a text is read was refused, the panel
showed the former value again, and Ctrl+S wrote the file without it. It waits for the end instead."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e29_b02_reponse_tardive_garde_le_choix as prepare
import test_e84_avancement as base
from app.engine import document
from test_e84_avancement import slow_ocr  # noqa: F401
from test_e84_v_champ_tape_perdu import _form_scan

DONE = "2 pages reconnues (1, 2)."


@pytest.mark.parametrize("part", ["Remplir", "Préparer"])
@pytest.mark.parametrize("then", ["wait", "save"])
def test_the_value_left_during_the_reading_is_written(part, then, monkeypatch, slow_ocr, make_page, server, ui,  # noqa: F811
                                                      tmp_path):
    monkeypatch.setattr(base, "STEP", 3)
    path = tmp_path / "formulaire.pdf"
    path.write_bytes(_form_scan())
    page = make_page(server)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    if part == "Préparer":
        page.locator(prepare.MODE).get_by_role("button", name=part, exact=True).click()
        prepare._click_box(page, "nom")
        control = page.locator(prepare.PROPS).get_by_label("Nom", exact=True)
    else:
        control = page.locator("#panel-form").get_by_label("nom", exact=True)
    expect(control).to_be_visible()
    page.locator("#e84-proposal").get_by_role("button", name="Reconnaître le texte", exact=True).click()
    page.wait_for_function("window.EditorOcr.reading()")
    control.fill("Jeanne Martin")
    page.keyboard.press("Tab")
    if then == "save":
        page.keyboard.press("Control+s")
    page.wait_for_timeout(500)
    assert page.evaluate("window.EditorOcr.reading()"), "precondition"
    messages = page.locator("#messages > .message")
    expect(messages.filter(has_text=DONE)).to_have_count(1, timeout=20000)
    if then == "save":
        expect(messages.filter(has_text="Document enregistré")).to_have_count(1, timeout=10000)
    else:
        page.wait_for_timeout(1500)
    expect(control).to_have_value("Jeanne Martin")
    with document.locked() as doc:
        field = next(doc[0].widgets())
        assert "Jeanne Martin" in (field.field_name, field.field_value), messages.all_inner_texts()
    if then == "save":
        with pymupdf.open(path) as saved:
            field = next(saved[0].widgets())
            assert "Jeanne Martin" in (field.field_name, field.field_value), "the file was written without the value"


def test_a_value_waiting_never_reaches_the_document_opened_next(monkeypatch, slow_ocr, make_page, server, ui):  # noqa: F811
    monkeypatch.setattr(base, "STEP", 2)
    page = make_page(server)
    page.on("dialog", lambda d: d.accept())
    ui.open_bytes(page, "un.pdf", _form_scan())
    ui.wait_open(page, "un.pdf", 2)
    ui.open_task(page, "Formulaire")
    page.locator("#e84-proposal").get_by_role("button", name="Reconnaître le texte", exact=True).click()
    page.wait_for_function("window.EditorOcr.reading()")
    page.locator("#panel-form").get_by_label("nom", exact=True).fill("Jeanne Martin")
    page.keyboard.press("Tab")
    ui.open_bytes(page, "deux.pdf", _form_scan())
    expect(page.locator("#doc-name")).to_have_text("deux.pdf", timeout=30000)
    page.wait_for_timeout(4500)
    with document.locked() as doc:
        assert not next(doc[0].widgets()).field_value
