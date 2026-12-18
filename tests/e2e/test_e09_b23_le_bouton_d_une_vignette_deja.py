"""Step 09, style pass of lot B2: the button « … » of a thumbnail vanishes while its menu is open.

Gap: with pages 1 and 3 selected (the state of the capture), the menu opened by the button « … »
of the thumbnail of page 3 sits where the mock-up puts it, but as soon as the pointer leaves the
thumbnail to go to an entry of the menu the button « … » is no longer drawn (``display: none``):
a thumbnail already selected does not get the class of the open menu. (A thumbnail that was not
selected keeps its button: the thumbnails are drawn again when the click selects it.)

Expected, as the mock-up (src/B.html: ``.thumb:hover .more,.thumb.is-menu .more{display:flex}``;
state #menu, capture B-menu-vignette.png): for as long as its menu is open, the thumbnail keeps
its button « … » (32 x 32 px, at its top right corner), the pointer on it or not.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

SIZE = (1440, 900)

_BOX = """(sel) => {
  const el = document.querySelector(sel);
  if (!el || !el.getClientRects().length) return null;
  const r = el.getBoundingClientRect();
  return {width: r.width, height: r.height};
}"""


def test_more_button_stays_on_the_thumbnail_while_its_menu_is_open(page, ui, browser):
    page.set_viewport_size({"width": SIZE[0], "height": SIZE[1]})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    ui.open_task(page, "Pages")
    # the state #menu of the mock-up: pages 1 and 3 selected, the menu of the thumbnail of page 3
    page.locator('.thumb[data-page="0"] .sheet').click()
    sheet = page.locator('.thumb[data-page="2"] .sheet')
    sheet.click(modifiers=["Control"])
    page.wait_for_function("document.querySelectorAll('.thumb.is-sel').length === 2")
    sheet.hover()
    more = page.get_by_role("button", name="Actions de la page 3", exact=True)
    more.wait_for(state="visible")
    more.click()
    menu = page.get_by_role("menu")
    menu.wait_for(state="visible")
    # the pointer goes to the menu, as a user who is about to choose an entry
    box = menu.bounding_box()
    page.mouse.move(box["x"] + box["width"] - 20, box["y"] + 14)
    page.wait_for_timeout(200)
    assert menu.is_visible(), "set up: the menu closed when the pointer moved into it"
    got = page.evaluate(_BOX, '.thumb[data-page="2"] .more')

    context = browser.new_context(viewport={"width": SIZE[0], "height": SIZE[1]}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "menu", "clair")
        mock.mouse.move(1, 300)  # the pointer away from the thumbnail
        want = mock.evaluate(_BOX, ".thumb.is-menu .more")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want, "set up: the mock-up does not show the button of the thumbnail of its menu"
    assert got and abs(got["width"] - want["width"]) <= 1 and abs(got["height"] - want["height"]) <= 1, (
        f"button « … » of the thumbnail whose menu is open, the pointer in the menu: application {got}"
        f" (None: not drawn), mock-up {want}")
