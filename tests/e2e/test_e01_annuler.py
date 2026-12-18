"""Undo and redo from the page: buttons, shortcuts, disabled states, failed operation."""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs


def test_undo_redo_buttons_and_shortcuts(ext_page, ui):
    page = ext_page
    ui.open_bytes(page, "u.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "u.pdf", 1)
    undo = page.get_by_role("button", name="Annuler", exact=True)
    redo = page.get_by_role("button", name="Rétablir", exact=True)
    expect(undo).to_be_disabled()
    expect(redo).to_be_disabled()

    page.get_by_role("button", name="Tamponner").click()
    page.get_by_role("button", name="Tamponner").click()
    expect(undo).to_be_enabled()
    expect(redo).to_be_disabled()

    undo.click()
    expect(redo).to_be_enabled()
    expect(undo).to_be_enabled()
    page.keyboard.press("Control+z")
    expect(undo).to_be_disabled()
    expect(page.locator("#doc-modified")).to_be_hidden()

    page.keyboard.press("Control+y")
    expect(undo).to_be_enabled()
    page.keyboard.press("Control+Shift+z")
    expect(redo).to_be_disabled()
    expect(page.locator("#doc-modified")).to_be_visible()
    text = page.evaluate("""async () => {
        const r = await fetch('/api/fake/stamp', {method: 'POST'}); return r.status; }""")
    assert text == 403  # no token: refused

    redo_btn_state = page.evaluate("Editor.state.doc.can_redo")
    assert redo_btn_state is False
    undo.click()
    expect(redo).to_be_enabled()
    page.get_by_role("button", name="Tamponner").click()
    expect(redo).to_be_disabled()


def test_failed_operation_keeps_document_and_says_so(ext_page, ui):
    page = ext_page
    ui.open_bytes(page, "f.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "f.pdf", 3)
    page.get_by_role("button", name="Opération en échec").click()
    expect(page.locator(".message.error")).to_have_text(
        "L'opération a échoué.")
    ui.wait_open(page, "f.pdf", 3)
    expect(page.locator("#doc-modified")).to_be_hidden()
    expect(page.get_by_role("button", name="Annuler", exact=True)).to_be_disabled()


def test_failed_operation_shows_the_label_of_the_module(ext_page, ui):
    page = ext_page
    ui.open_bytes(page, "l.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "l.pdf", 1)
    page.evaluate("Editor.api('/api/fake/fail-labelled', {json: {}}).catch(() => null)")
    expect(page.locator(".message.error").last).to_have_text(
        "L'opération « Tampon raté » a échoué.")
