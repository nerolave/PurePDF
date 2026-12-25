"""Step 99-ecrans, ergonomics pass: a click on a cell while another one is being corrected."""

from __future__ import annotations

from playwright.sync_api import expect

from test_ia_ecrans import cell, dialog, read, readers  # noqa: F401 (readers is a fixture)


def _press(page, r, c):
    box = cell(page, r, c).bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.wait_for_timeout(60)   # a finger does not press and release in the same instant
    page.mouse.up()


def test_a_click_on_a_cell_opens_it_while_another_is_corrected(page, server, readers):  # noqa: F811
    """Défaut : la case en correction s'élargit ; l'appui sur une autre case referme la première, les colonnes
    glissent sous la souris avant le relâchement, et le clic est perdu : la case cliquée ne s'ouvre pas.
    Attendu (recette 3) : un clic sur une case la corrige, même quand une autre est ouverte."""
    readers.rows = [["QF", "T1", "T2", "T3", "T4", "T5"], ["A", "22", "21", "21", "20", "19"], ["B", "35", "34", "34", "32", "31"],
                    ["C", "46", "46", "45", "41", "40"]]
    readers.least = {}
    read(page, server)
    _press(page, 1, 3)   # precondition: with no cell open, the same click opens the cell
    expect(cell(page, 1, 3).locator("textarea")).to_be_focused()
    page.keyboard.press("Escape")
    expect(dialog(page).locator("textarea")).to_have_count(0)
    _press(page, 1, 1)
    page.keyboard.type("23")
    _press(page, 1, 3)
    expect(cell(page, 1, 1)).to_have_text("23")
    expect(cell(page, 1, 3).locator("textarea")).to_be_focused(timeout=2000)
