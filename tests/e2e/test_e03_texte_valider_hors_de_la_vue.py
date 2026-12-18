"""Defect: the Valider and Annuler buttons of the text block open outside the visible page area.

Recette 03, point 3 ("Valider" button, "Annuler"). The bar of the block (Police,
Taille, Couleur, Valider, Annuler) is about 580 px wide and starts at the left
edge of the block: a click in the middle of the page, in the default window
(1280 x 900), puts Valider and Annuler beyond the right edge of the viewer, under
the Formulaire panel; the user must scroll sideways to find them (at 1024 x 700,
any click right of the first sixth of the page does the same).
Expected: once the block is open, Valider and Annuler lie inside the visible
part of the viewer, without scrolling.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs


def test_block_buttons_visible_after_a_click_in_the_middle_of_the_page(page, ui):
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    ui.command(page, "Texte").click()
    img = page.locator("#page-image").bounding_box()
    x, y = img["x"] + img["width"] * 0.5, img["y"] + img["height"] * 0.25
    page.mouse.click(x, y)
    block = page.locator(".e03-text")
    expect(block).to_be_visible()
    area = page.get_by_label("Texte à ajouter").bounding_box()
    assert abs(area["x"] - x) <= 2 and abs(area["y"] - y) <= 2  # precondition: opened where clicked
    page.keyboard.type("Milieu")
    # Step 09 (recette point 9): Valider and Annuler are in the panel (« Mise en forme »), in the window
    side = page.locator("#side").bounding_box()
    bar = page.locator("#side").get_by_role("toolbar", name="Mise en forme du texte")
    outside = {}
    for name in ("Valider", "Annuler"):
        box = bar.get_by_role("button", name=name, exact=True).bounding_box()
        if box["x"] < side["x"] or box["x"] + box["width"] > side["x"] + side["width"] \
                or box["y"] + box["height"] > page.viewport_size["height"]:
            outside[name] = (round(box["x"]), round(box["x"] + box["width"]))
    assert not outside, f"outside the panel {side}: {outside}"
