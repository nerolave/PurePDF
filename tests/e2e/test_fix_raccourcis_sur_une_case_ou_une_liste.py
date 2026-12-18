"""Fix of 2026-11-29 (review of the page, finding 11): Ctrl+Z, Ctrl+Y and Ctrl+0 did nothing while a
check box, a radio button or a list outside the page had the focus.

Defect: the base left these keys to « the control » for every INPUT and SELECT, but a check box, a
radio button or a list has no undo of its own: the key was dead on « Tourner toutes les pages » and
on the boxes and lists of the panel « Formulaire ».

Expected: on such a control the keys do what they do on a button (the last operation undone or
redone, the zoom back to 100 %); a field of text keeps them for its own text.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

PANEL = "#panel-form"


def _two_pages() -> bytes:
    doc = pymupdf.open()
    for n in range(2):
        doc.new_page(width=595, height=842).insert_text((60, 90), f"Page {n + 1}", fontsize=22)
    data = doc.tobytes()
    doc.close()
    return data


def _rotation(page) -> int:
    return page.evaluate("Editor.state.doc.pages[0].rotation")


def _turned(page, ui):
    """Two pages, the first turned to the right, the focus on « Tourner toutes les pages »."""
    ui.open_bytes(page, "deux.pdf", _two_pages())
    ui.wait_open(page, "deux.pdf", 2)
    before = _rotation(page)
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function("r => Editor.state.doc.pages[0].rotation !== r", arg=before)
    expect(page.locator("#btn-undo")).to_be_enabled()
    box = page.locator("#pages-rotate-all")
    box.focus()
    assert page.evaluate("document.activeElement.id") == "pages-rotate-all"
    return before


def _form(page, ui):
    ui.open_bytes(page, "types.pdf", f.kinds_pdf())
    ui.wait_open(page, "types.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")


def test_ctrl_z_then_ctrl_y_on_a_check_box_of_the_panel_pages(page, ui):
    before = _turned(page, ui)
    turned = _rotation(page)

    page.keyboard.press("Control+z")
    page.wait_for_function("r => Editor.state.doc.pages[0].rotation === r", arg=before)
    expect(page.locator("#btn-redo")).to_be_enabled()

    page.locator("#pages-rotate-all").focus()
    page.keyboard.press("Control+y")
    page.wait_for_function("r => Editor.state.doc.pages[0].rotation === r", arg=turned)


def test_ctrl_0_on_a_check_box_of_the_panel_pages(page, ui):
    _turned(page, ui)
    page.evaluate("Editor.setZoom(1.5)")
    page.locator("#pages-rotate-all").focus()

    page.keyboard.press("Control+0")
    page.wait_for_function("Math.abs(Editor.state.zoom - 1) < 1e-6")


def test_ctrl_z_on_a_box_ticked_in_the_panel_formulaire(page, ui):
    _form(page, ui)
    box = page.locator(PANEL).get_by_label("accord", exact=True)
    expect(box).not_to_be_checked()
    box.click()
    expect(page.locator("#btn-undo")).to_be_enabled()
    page.wait_for_function("Editor.state.doc.can_undo && Editor.state.doc.modified")
    expect(box).to_be_checked()
    box.focus()

    page.keyboard.press("Control+z")
    expect(page.locator("#btn-redo")).to_be_enabled()
    expect(page.locator(PANEL).get_by_label("accord", exact=True)).not_to_be_checked()


def test_ctrl_0_on_a_list_of_the_panel_formulaire(page, ui):
    _form(page, ui)
    page.evaluate("Editor.setZoom(1.5)")
    choice = page.locator(PANEL + " select").first
    choice.focus()
    assert page.evaluate("document.activeElement.tagName") == "SELECT"

    page.keyboard.press("Control+0")
    page.wait_for_function("Math.abs(Editor.state.zoom - 1) < 1e-6")


def test_a_field_of_text_keeps_ctrl_z_and_ctrl_0_for_itself(page, ui):
    _form(page, ui)
    box = page.locator(PANEL).get_by_label("accord", exact=True)
    box.click()
    page.wait_for_function("Editor.state.doc.can_undo && Editor.state.doc.modified")
    revision = page.evaluate("Editor.state.doc.revision")
    page.evaluate("Editor.setZoom(1.5)")
    name = page.locator(PANEL).get_by_label("nom", exact=True)
    name.click()
    page.keyboard.type("abc")

    page.keyboard.press("Control+z")
    page.keyboard.press("Control+0")
    page.wait_for_timeout(600)

    assert page.evaluate("Editor.state.doc.revision") == revision, "the document was not undone"
    assert page.evaluate("Editor.state.zoom") == 1.5
    expect(page.locator(PANEL).get_by_label("accord", exact=True)).to_be_checked()
