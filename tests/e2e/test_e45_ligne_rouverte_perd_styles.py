"""Defect of the ergonomics pass, step 45, round 1: a line struck and highlighted by « Modifier la
ligne », opened again to fix one letter, shows neither style and loses both at « Valider ».

Recette 45, point 1 (the buttons say the state by aria-pressed) and the guide docs/e45_guide.md
(« Sélectionnez les lettres et cliquez de nouveau sur Barré ou Surligné : le bouton se relâche et le
style part »): on a line written with Barré and Surligné, the caret in it, the bar shows both buttons
released, and the user who only fixes a typo then validates loses the line and the fill without having
seen them go. Expected: the reopened line says its styles (Barré and Surligné pressed at the caret), and
a typo fixed then « Valider » keeps the line struck and highlighted in the PDF.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e07_parcours import analysis, at, open_case, tool, zone
from test_e45_barre_surligne import YELLOW, button, fills, strokes, styles

TEXT = "Résultats de l'exercice"


def _open_line(page):
    ln = next(l for b in analysis(page)["blocks"] for l in b["lines"] if l["text"] == TEXT)
    page.locator("#page-image").click(position=at(page, ln["display_rect"]))
    expect(zone(page)).to_be_visible()


def test_line_struck_and_highlighted_reopened_keeps_its_styles(page, ui):
    open_case(page, ui, "rapport")
    tool(page, "Modifier la ligne", ui=ui)
    before = len(strokes())
    _open_line(page)
    zone(page).click()
    page.keyboard.press("Control+a")
    button(page, "Barré").click()
    button(page, "Surligné").click()
    assert styles(zone(page)) == [[TEXT, True, YELLOW, False]], styles(zone(page))
    button(page, "Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Ligne modifiée.")
    # precondition, read on the PDF: the line is struck and highlighted
    assert len(strokes()) == before + 1, (before, strokes())
    assert len(fills(YELLOW)) == 1, fills(YELLOW)

    # the same line opened again, the caret at its end, one letter fixed
    _open_line(page)
    zone(page).click()
    page.keyboard.press("End")
    page.wait_for_timeout(300)
    shown = [button(page, "Barré").get_attribute("aria-pressed"),
             button(page, "Surligné").get_attribute("aria-pressed")]
    page.keyboard.press("Backspace")
    page.keyboard.type("e")
    button(page, "Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Ligne modifiée")
    kept = [len(strokes()) - before, len(fills(YELLOW))]
    assert shown == ["true", "true"] and kept == [1, 1], (
        f"reopened line: Barré, Surligné pressed = {shown} (expected true, true); after a typo fixed, "
        f"lines added and yellow fills on the page = {kept} (expected 1, 1)")
