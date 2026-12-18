"""Review of the page, finding 1: the text typed in a form field is lost by the closing gestures.

A text field of « Formulaire » (the list of the panel, or the control on the page) writes its
value on leaving the field or on Entrée. Ctrl+W, « Fermer le document », Ctrl+N and the closing
of the window, done while the caret is still in the field, went on before that write: the engine
said « not modified », the document closed without a question and the value was gone.

Expected: each of these gestures first writes the value being typed. The document then has a
change not saved, so the usual question is asked; refused, the document stays open and holds
the value.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs

PANEL = "#panel-form"
NOM_JS = "Editor.api('/api/overlay/fields').then((r) => r.fields.find((f) => f.name === 'nom').value)"


def _open(page, ui):
    ui.open_bytes(page, "formulaire.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    assert page.evaluate("Editor.state.doc.modified") is False  # precondition: nothing to save


def _refuse_dialogs(page) -> list:
    asked = []

    def on_dialog(dialog):
        asked.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", on_dialog)
    return asked


def _type_in_panel(page, text):
    page.locator(PANEL).get_by_label("nom").click()
    page.keyboard.type(text)
    expect(page.locator(PANEL).get_by_label("nom")).to_have_value(text)


def _still_open_with(page, asked, text):
    page.wait_for_function("() => window.__closed !== undefined", timeout=10000)
    assert asked, "no question was asked before closing"
    assert "modifications non enregistrées" in asked[0]
    assert page.evaluate("!!Editor.state.doc"), "the document was closed"
    assert page.evaluate(NOM_JS) == text


def test_ctrl_w_writes_the_field_of_the_panel_before_closing(page, ui):
    _open(page, ui)
    asked = _refuse_dialogs(page)
    _type_in_panel(page, "Jeanne Martin")
    page.keyboard.press("Control+w")
    page.wait_for_timeout(1500)  # the key gives no promise to wait for: the question or the closing
    assert asked, "no question was asked before closing"
    assert "modifications non enregistrées" in asked[0]
    assert page.evaluate("!!Editor.state.doc"), "the document was closed"
    assert page.evaluate(NOM_JS) == "Jeanne Martin"


def test_ctrl_w_writes_the_field_on_the_page_before_closing(page, ui):
    _open(page, ui)
    asked = _refuse_dialogs(page)
    control = page.locator("#form-layer").get_by_label("nom", exact=True)
    control.click()
    page.keyboard.type("Sur la page")
    expect(control).to_have_value("Sur la page")
    page.keyboard.press("Control+w")
    page.wait_for_timeout(1500)
    assert asked, "no question was asked before closing"
    assert page.evaluate("!!Editor.state.doc"), "the document was closed"
    assert page.evaluate(NOM_JS) == "Sur la page"


def test_close_document_called_with_the_caret_in_the_field_writes_it_first(page, ui):
    """« Fermer le document » of a tab (onglets.js) and of the bar both end in Editor.closeDocument."""
    _open(page, ui)
    asked = _refuse_dialogs(page)
    _type_in_panel(page, "Par le bouton")
    page.evaluate("() => { window.__closed = undefined; Editor.closeDocument().then((r) => { window.__closed = r; }); }")
    _still_open_with(page, asked, "Par le bouton")
    assert page.evaluate("window.__closed") is False


def test_ctrl_n_writes_the_field_before_the_blank_page(page, ui):
    _open(page, ui)
    asked = _refuse_dialogs(page)
    _type_in_panel(page, "Avant la page vierge")
    page.keyboard.press("Control+n")
    page.wait_for_timeout(1500)
    assert asked, "no question was asked before the blank page"
    assert page.evaluate("Editor.state.doc.name") == "formulaire.pdf"
    assert page.evaluate(NOM_JS) == "Avant la page vierge"


def test_closing_the_window_writes_the_field_then_asks_to_save(page, ui):
    """The window (app/window.py) calls Editor.askClose(modified) with what the engine said."""
    _open(page, ui)
    _type_in_panel(page, "Avant de fermer")
    page.evaluate("() => { Editor.askClose(false); }")
    expect(page.locator("#close-dialog")).to_be_visible()
    expect(page.locator("#close-text")).to_contain_text("modifications non enregistrées")
    page.keyboard.press("Escape")
    expect(page.locator("#close-dialog")).to_be_hidden()
    assert page.evaluate(NOM_JS) == "Avant de fermer"
