"""Defect: filling the Formulaire panel by keyboard loses the focus after each change.

Recette 03, point 13 (changing a value writes it). After a text field is changed
and left by Tab, the panel is rebuilt once the value is written: the control that
Tab had just focused is destroyed and the focus falls back to <body>. Everything
typed next (a Space to tick the following box, the next field's text) goes
nowhere. Expected: after Tab, the next control keeps the focus, so Space ticks
the "accord" box that follows "nom".
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs


def _open_form(page, ui):
    ui.open_bytes(page, "formulaire.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    expect(page.locator("#panel-form").get_by_label("nom")).to_be_visible()


def test_tab_order_goes_from_nom_to_accord_without_change(page, ui):
    """Precondition, read on its own: Tab from "nom" (unchanged) lands on "accord"."""
    _open_form(page, ui)
    panel = page.locator("#panel-form")
    panel.get_by_label("nom").focus()
    page.keyboard.press("Tab")
    expect(panel.get_by_label("accord")).to_be_focused()


def test_space_after_tab_ticks_the_next_box_once_nom_is_written(page, ui):
    _open_form(page, ui)
    panel = page.locator("#panel-form")
    panel.get_by_label("nom").fill("Jeanne Martin")
    with page.expect_response("**/api/overlay/fields"):
        panel.get_by_label("nom").press("Tab")
    page.wait_for_function("Editor.state.doc.undo_label === \"Remplissage d'un champ\"")
    page.wait_for_timeout(300)  # let the panel render the fields it just read
    expect(panel.get_by_label("nom")).to_have_value("Jeanne Martin")
    page.keyboard.press("Space")
    expect(panel.get_by_label("accord")).to_be_checked(timeout=3000)
