"""Formulaire panel by keyboard, and every way to save (B01 and B02, whole category).

B01: no field write loses the focus or the caret, whatever the kind of field
(text, check box, radio) and the key that wrote it (Tab, Entrée, Espace, a
click elsewhere), and the panel stays usable by keyboard after Annuler.
B02: the value the panel shows is the one in the file, by the Enregistrer
button, by Ctrl+Maj+S, and when a write is still under way at the save.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs

WRITTEN = "Editor.state.doc.undo_label === \"Remplissage d'un champ\""


def _open_form(page, ui):
    ui.open_bytes(page, "formulaire.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    panel = page.locator("#panel-form")
    expect(panel.get_by_label("nom")).to_be_visible()
    return panel


def _delay(page, path, ms=600):
    """Makes the calls to `path` go late: a rebuild lands while the user types, a write is under way."""
    page.evaluate("""([path, ms]) => {
        const real = window.fetch;
        window.fetch = (url, init) => String(url).split('?')[0].endsWith(path)
            ? new Promise(r => setTimeout(r, ms)).then(() => real(url, init)) : real(url, init);
    }""", [path, ms])


def _delay_field_list(page):
    _delay(page, "/api/overlay/fields")


def _values(path):
    doc = pymupdf.open(path)
    try:
        return {w.field_name: w.field_value for p in doc for w in p.widgets()}
    finally:
        doc.close()


def _give_a_file(page, target):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def test_enter_writes_the_text_and_keeps_the_caret(page, ui):
    panel = _open_form(page, ui)
    nom = panel.get_by_label("nom")
    nom.click()
    page.keyboard.type("Jeanne")
    with page.expect_response("**/api/overlay/fields"):
        page.keyboard.press("Enter")
    page.wait_for_function(WRITTEN)
    page.wait_for_timeout(300)
    expect(nom).to_be_focused()
    page.keyboard.type(" Martin")
    expect(nom).to_have_value("Jeanne Martin")


def test_space_on_a_box_then_tab_and_space_on_a_radio(page, ui):
    panel = _open_form(page, ui)
    panel.get_by_label("accord").focus()
    with page.expect_response("**/api/overlay/fields"):
        page.keyboard.press("Space")
    page.wait_for_function(WRITTEN)
    page.wait_for_timeout(300)
    expect(panel.get_by_label("accord")).to_be_focused()
    expect(panel.get_by_label("accord")).to_be_checked()
    page.keyboard.press("Tab")
    oui = panel.get_by_role("radio", name="Oui")
    expect(oui).to_be_focused()
    with page.expect_response("**/api/overlay/fields"):
        page.keyboard.press("Space")
    page.wait_for_timeout(300)
    expect(oui).to_be_focused()
    expect(oui).to_be_checked()


def test_text_typed_while_the_panel_rebuilds_is_kept_and_written(page, ui, tmp_path):
    panel = _open_form(page, ui)
    _delay_field_list(page)
    panel.get_by_label("nom").fill("Jeanne")
    with page.expect_response("**/api/overlay/fields"):
        panel.get_by_label("remarque").click()  # leaves nom: written, panel rebuilt late
        page.keyboard.type("abc")
    page.wait_for_timeout(300)
    remarque = panel.get_by_label("remarque")
    expect(remarque).to_be_focused()
    expect(remarque).to_have_value("abc")
    page.keyboard.type("d")
    expect(remarque).to_have_value("abcd")
    target = tmp_path / "rempli.pdf"
    page.keyboard.press("Control+Shift+s")
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    values = _values(target)
    assert values["nom"] == "Jeanne" and values["remarque"] == "abcd", values


def test_panel_usable_by_keyboard_after_undo(page, ui):
    panel = _open_form(page, ui)
    accord = panel.get_by_label("accord")
    accord.focus()
    page.keyboard.press("Space")
    page.wait_for_function(WRITTEN)
    page.locator("#btn-undo").click()
    expect(accord).not_to_be_checked()
    accord.focus()
    page.keyboard.press("Space")
    expect(accord).to_be_checked()
    page.wait_for_function(WRITTEN)
    page.wait_for_timeout(300)
    expect(accord).to_be_focused()
    expect(accord).to_be_checked()


SAVED_TIMES = """() => [...document.querySelectorAll('#messages .message.success')]
    .filter((m) => m.textContent.includes('Document enregistré'))
    .reduce((n, m) => n + Number(m.dataset.count || 1), 0)"""


def _saved_times(page) -> int:
    """How many times « Document enregistré » was told: since step 11 a repeated message
    keeps one line of the box with its count (data-count)."""
    return page.evaluate(SAVED_TIMES)


def _expect_saved(page, times):
    page.wait_for_function(f"(n) => ({SAVED_TIMES})() === n", arg=times)


def test_save_button_saves_the_text_still_in_the_field_once(page, ui, tmp_path):
    panel = _open_form(page, ui)
    target = tmp_path / "rempli.pdf"
    _give_a_file(page, target)
    _delay(page, "/api/overlay/field")  # the write that the click starts is still under way at the save
    panel.get_by_label("nom").click()
    page.keyboard.type("Jeanne Martin")
    before = _saved_times(page)
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    _expect_saved(page, before + 1)
    page.wait_for_timeout(500)
    assert _saved_times(page) == before + 1  # one save, not two
    assert _values(target)["nom"] == "Jeanne Martin"


def test_ctrl_s_waits_for_a_box_write_under_way(page, ui, tmp_path):
    panel = _open_form(page, ui)
    target = tmp_path / "rempli.pdf"
    _give_a_file(page, target)
    panel.get_by_label("accord").focus()
    page.keyboard.press("Space")
    page.keyboard.press("Control+s")  # the write of the box is still under way
    _expect_saved(page, 2)
    values = _values(target)
    assert values["accord"] not in (None, "", "Off", False), values
