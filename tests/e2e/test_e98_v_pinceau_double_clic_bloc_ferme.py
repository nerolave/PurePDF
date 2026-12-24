"""Step 98 (24/B05): the painter kept, a double click on a word of a block still closed: the first
click only opens the block and paints nothing, so the second one has to paint its word, as before."""

from __future__ import annotations

from playwright.sync_api import expect

import test_e24_pinceau_page as e24


def test_a_double_click_on_a_closed_block_opens_it_and_paints_the_word(page, ui):
    e24.open_doc(page, ui)
    e24.tool(page, ui, "Modifier le paragraphe")
    e24.open_block(page, 0, "Une phrase")
    e24.click_char(page, "Important", 3)
    e24.brush(page).dblclick()
    page.locator("#panel-slot").get_by_role("button", name="Annuler", exact=True).click()
    expect(e24.zone(page)).to_have_count(0)
    rect = e24.block(page, 0, "Un autre")["lines"][0]["display_rect"]
    at, box = e24.at(page, rect, 0.12, 0.5), page.locator("#page-image").bounding_box()
    page.mouse.move(round(box["x"] + at["x"]), round(box["y"] + at["y"]))
    page.mouse.down(click_count=1)
    page.mouse.up(click_count=1)
    expect(e24.zone(page)).to_be_visible()
    page.mouse.down(click_count=2)
    page.mouse.up(click_count=2)
    page.wait_for_timeout(300)
    assert any(p[3] == "true" for p in e24.passages(page)), e24.passages(page)
