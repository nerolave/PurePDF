"""A second click on the button « … » of a thumbnail leaves its menu open instead of closing it.

Recette 09, point 2 (the button « … » of a thumbnail opens the menu of the right click). The button
that opens a menu is expected to close it at the next click, as every menu button does; here
the click handler of « … » (pages.js) always calls openMenu, so the menu is closed by the
click outside and opened again at once: the button that opened the menu cannot close it, only
Échap or a click elsewhere do.

Expected: with the menu of a thumbnail open, a click on its button « … » closes the menu.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e09_captures_aide as aide


def test_a_second_click_on_the_button_of_a_thumbnail_closes_its_menu(page, ui):
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    thumb = page.locator("#thumbnails .thumb").nth(1)
    thumb.hover()
    more = thumb.locator(".more")
    more.click()
    menu = page.locator("#thumb-menu")
    expect(menu).to_be_visible()  # the decor: the first click opened the menu

    more.click()
    page.wait_for_timeout(300)

    assert not menu.is_visible(), (
        "the menu of the thumbnail is still open after a second click on its button « … »: "
        "the button that opens the menu does not close it")


def test_the_button_toggles_its_menu_and_says_so(page, ui):
    """A third click opens the menu again; the button tells whether its menu is open (aria-expanded)."""
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    thumb = page.locator("#thumbnails .thumb").nth(1)
    thumb.hover()
    more = thumb.locator(".more")
    menu = page.locator("#thumb-menu")
    more.click()
    expect(menu).to_be_visible()
    expect(more).to_have_attribute("aria-expanded", "true")
    more.click()
    expect(menu).to_be_hidden()
    expect(more).to_have_attribute("aria-expanded", "false")

    more.click()
    expect(menu).to_be_visible()  # the next click opens it again
    expect(menu).to_contain_text("Page 2")
    # the button « … » of another thumbnail (the one above: the menu covers the one below),
    # the menu open: the menu goes to that page instead of closing
    other = page.locator("#thumbnails .thumb").nth(0)
    other.hover()
    other.locator(".more").click()
    expect(menu).to_be_visible()
    expect(menu).to_contain_text("Page 1")
