"""Step 24, B07 (recipe point 16): the brush button and Ctrl+Maj+C share one copied formatting,
kept until the next copy. A copy by the button, the painter then released by Échap (the block
staying open), is applied by Ctrl+Maj+V on another word; a copy by Ctrl+Maj+C elsewhere then
replaces it, and Ctrl+Maj+V applies the new one, never the one of the button.

Before this test only the order Ctrl+Maj+C then Ctrl+Maj+V was proved.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e24_pinceau_page as h

ITALIC = "page:TimesNewRomanPS-ItalicMT"


def test_copy_of_the_button_is_the_copy_of_the_shortcuts_until_the_next_copy(page, ui):
    h.open_doc(page, ui)
    h.tool(page, ui, "Modifier le paragraphe")
    h.open_block(page, 0, "Une phrase")
    if h.span(page, "phrase")["font"] != "page:TimesNewRomanPSMT" or h.span(page, "page.")["italic"] == "true":
        raise RuntimeError(f"unexpected passages of the block: {h.passages(page)}")
    # the button copies « Important » (bold, red, 14 points), Échap releases the painter only
    h.click_char(page, "Important", 2)
    h.brush(page).click()
    expect(h.brush(page)).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Escape")
    expect(h.brush(page)).to_have_attribute("aria-pressed", "false")
    expect(h.zone(page)).to_be_visible()
    # Ctrl+Maj+V on another word applies the copy of the button
    h.click_char(page, "phrase", 2)
    page.keyboard.press("Control+Shift+V")
    got = h.span(page, "phrase")
    assert (got["text"], got["font"], got["size"], got["bold"], got["color"]) == (
        "phrase", h.BOLD, 14.0, "true", "#cc1a1a"), got
    # Ctrl+Maj+C on « penché » replaces it: Ctrl+Maj+V now gives the italic, not the bold red
    h.click_char(page, "penché", 2)
    page.keyboard.press("Control+Shift+C")
    expect(h.brush(page)).to_have_attribute("aria-pressed", "false")
    h.click_char(page, "page.", 1)
    page.keyboard.press("Control+Shift+V")
    got = h.span(page, "page")
    assert (got["text"], got["font"], got["size"], got["bold"], got["italic"], got["color"]) == (
        "page", ITALIC, 11.0, "false", "true", "#000000"), got
    # the word of the button's copy keeps it
    assert h.span(page, "phrase")["font"] == h.BOLD
