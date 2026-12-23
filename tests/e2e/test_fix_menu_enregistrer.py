"""One button « Enregistrer » and its menu in the top bar (decision of the human, 2026-12-10).

The bar showed « Enregistrer », « Enregistrer sous » and « Enregistrer une copie » side by side. It now
shows one button « Enregistrer » that opens a menu: « Enregistrer » (Ctrl+S) and « Enregistrer sous… »
(Ctrl+Maj+S); the copy left the bar. Ctrl+S and Ctrl+Maj+S stay direct.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e01_pdfs


def _stamped(page, ui, name="doc.pdf"):
    ui.open_bytes(page, name, e01_pdfs.simple_pdf())
    ui.wait_open(page, name, 1)
    page.get_by_role("button", name="Tamponner").click()
    expect(page.locator("#doc-modified")).to_be_visible()


def test_the_bar_shows_one_save_button_and_no_copy(page):
    bar = page.locator("#toolbar")
    expect(bar.locator("#btn-save-menu")).to_be_visible()
    expect(bar.locator("#btn-save-menu")).to_have_text("Enregistrer")
    expect(page.locator("#btn-save-menu")).to_be_disabled()  # no document
    assert page.locator("#btn-save-copy").count() == 0
    assert bar.locator("#btn-save, #btn-save-as").count() == 0, "the two entries live in the menu"
    expect(page.locator("#save-menu")).to_be_hidden()


def test_the_menu_holds_save_and_save_as(ext_page, ui):
    page = ext_page
    _stamped(page, ui)
    button = page.locator("#btn-save-menu")
    expect(button).to_be_enabled()
    expect(button.locator("#save-dot")).to_be_visible()  # the dot of the changes stays in sight
    button.click()
    menu = page.get_by_role("menu", name="Enregistrer")
    expect(menu).to_be_visible()
    expect(button).to_have_attribute("aria-expanded", "true")
    items = menu.get_by_role("menuitem")
    expect(items).to_have_count(6)  # and the three copies (test_fix_copies_enregistrer.py, step 92), the return (step 93)
    expect(items.nth(0)).to_have_accessible_name("Enregistrer")
    expect(items.nth(1)).to_have_accessible_name("Enregistrer sous…")
    expect(items.nth(0)).to_contain_text("Ctrl+S")
    expect(items.nth(1)).to_contain_text("Ctrl+Maj+S")
    # below the button
    b, m = button.bounding_box(), menu.bounding_box()
    assert m["y"] >= b["y"] + b["height"] - 1 and abs(m["x"] - b["x"]) < 40, (b, m)
    # a click elsewhere closes it
    page.mouse.click(700, 500)
    expect(menu).to_be_hidden()
    expect(button).to_have_attribute("aria-expanded", "false")


def test_save_as_from_the_menu_writes_the_file(ext_page, ui, tmp_path):
    page = ext_page
    _stamped(page, ui)
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous…").click()
    expect(page.locator("#save-menu")).to_be_hidden()
    dialog = page.get_by_role("dialog", name="Enregistrer sous")
    expect(dialog).to_be_visible()
    target = tmp_path / "sortie.pdf"
    page.get_by_label("Chemin du fichier").fill(str(target))
    dialog.get_by_role("button", name="Valider").click()
    expect(dialog).to_be_hidden()
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert "STAMP" in pymupdf.open(target)[0].get_text()


def test_the_keyboard_opens_moves_and_closes_the_menu(ext_page, ui):
    page = ext_page
    _stamped(page, ui)
    button = page.locator("#btn-save-menu")
    button.focus()
    page.keyboard.press("Enter")
    menu = page.locator("#save-menu")
    expect(menu).to_be_visible()
    expect(page.locator("#btn-save")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(page.locator("#btn-save-as")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(page.locator("#btn-save-light")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(page.locator("#btn-save-locked")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(page.locator("#btn-save-biffed")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(page.locator("#btn-save-back")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(page.locator("#btn-save")).to_be_focused()  # it wraps
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(button).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(menu).to_be_visible()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")  # « Enregistrer sous… »
    expect(page.get_by_role("dialog", name="Enregistrer sous")).to_be_visible()
    expect(menu).to_be_hidden()


def test_ctrl_shift_s_stays_direct(ext_page, ui):
    page = ext_page
    _stamped(page, ui)
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+Shift+S")
    expect(page.get_by_role("dialog", name="Enregistrer sous")).to_be_visible()
    expect(page.locator("#save-menu")).to_be_hidden()
