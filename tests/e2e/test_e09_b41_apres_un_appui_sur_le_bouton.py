"""After a press on the button « … » of the open menu, released elsewhere, the next Entrée on the button is ignored.

Recette 09, points 2 and 16 (the button « … » of a thumbnail opens its menu; the menu of the
thumbnails is reached and activated with the keyboard). The correction of B38 remembers, at
the press, the button whose menu that press has just closed (pages.js, ``closedByMore``), and
the click handler of the button then returns without opening the menu. The mark is cleared
only by that click or by the next press of a pointer. When the press is released elsewhere
(the user slides off the button), no click comes: the mark stays, and the next activation of
the button without a pointer (Entrée or Espace on the focused button) is swallowed, nothing
opens. A second Entrée opens the menu.

Expected: with its menu closed, Entrée on the focused button « Actions de la page 2 » opens
the menu, whatever the mouse did before.
"""

from __future__ import annotations

from playwright.sync_api import expect

import pytest
import test_e09_captures_aide as aide


def test_enter_on_the_button_opens_the_menu_after_a_press_released_elsewhere(page, ui):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    thumb = page.locator('#thumbnails .thumb[data-page="1"]')
    more = thumb.locator(".more")
    menu = page.locator("#thumb-menu")

    thumb.hover()
    more.click()
    expect(menu).to_be_visible()  # the decor: the menu opened by its button
    box = more.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(700, 500, steps=4)  # the press slides off the button: no click
    page.mouse.up()
    expect(menu).to_be_hidden()  # the decor: the press closed the menu

    thumb.focus()
    page.keyboard.press("Tab")
    expect(more).to_be_focused()  # the decor: the keyboard is on the button
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)

    assert menu.is_visible(), (
        "Entrée on the focused button « Actions de la page 2 » opened nothing: the press released "
        "elsewhere left the button marked as having just closed its menu, and its next activation "
        "is swallowed (a second Entrée opens the menu)")
