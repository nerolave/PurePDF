"""Step 24, ergonomics: the brush button reached by Tab and pressed by Entrée copies the
formatting of the first letter of the block, not the one at the caret (recipe points 1 and 3).

Defect: the caret in the blue word « bleu » of the open block, the user goes to the brush with
Tab (through Police, Taille, Couleur, Gras, Italique, Souligné) and presses Entrée; a click on
« penché » then gives it the formatting of « Une », the start of the block (black, regular), not
the blue of « bleu ». The caret was lost on the way through the fields of the panel, and the
copy falls back to the first letter of the zone.

Expected: the formatting copied by the button pressed from the keyboard is the one at the
caret the user left in the block, as with a mouse click on the button: « penché » turns blue.
"""

from __future__ import annotations

import test_e24_pinceau_page as h

BLUE = "#1a33b3"


def test_brush_pressed_by_keyboard_copies_at_the_caret(page, ui):
    h.open_doc(page, ui)
    h.tool(page, ui, "Modifier le paragraphe")
    h.open_block(page, 0, "Une phrase")
    if h.span(page, "bleu")["color"] != BLUE or h.span(page, "penché")["color"] == BLUE:
        raise RuntimeError(f"unexpected decor: {h.passages(page)!r}")
    h.click_char(page, "bleu", 1)
    reached = False
    for _ in range(30):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.getAttribute('aria-label')") == h.LABEL:
            reached = True
            break
    if not reached:
        raise RuntimeError("Tab never reached the brush button")
    page.keyboard.press("Enter")
    if h.brush(page).get_attribute("aria-pressed") != "true":
        raise RuntimeError("Entrée did not load the painter")
    h.click_char(page, "penché", 2)
    got = h.span(page, "penché")
    assert got["color"] == BLUE, got
