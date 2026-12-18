"""Step 24, B02 (recipe point 16): outside the open block, and in a field of the panel « Mise en
forme », Ctrl+Maj+C keeps its behaviour from before the step: the painter does not take the key
(its event is not prevented), as for Ctrl+Maj+V; in the open block it takes it.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e24_pinceau_page as h


def _press(page, focus):
    page.evaluate("() => { window.__e24c = null; if (window.__e24on) return; window.__e24on = true;"
                  " window.addEventListener('keydown', (e) => {"
                  " if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'c') window.__e24c = e; }, true); }")
    focus()
    page.keyboard.press("Control+Shift+C")
    got = page.evaluate("window.__e24c && window.__e24c.defaultPrevented")
    if got is None:
        raise RuntimeError("the key Ctrl+Maj+C never reached the page")
    return got


def test_ctrl_shift_c_is_taken_only_in_the_open_block(page, ui):
    h.open_doc(page, ui)
    seen = {}
    image = lambda: page.locator("#page-image").focus()
    seen["no tool"] = _press(page, image)
    h.tool(page, ui, "Modifier le paragraphe")
    seen["tool, no block"] = _press(page, image)
    h.open_block(page, 0, "Une phrase")
    seen["field of the panel"] = _press(page, lambda: h.bar(page).get_by_label("Taille").focus())
    seen["open block"] = _press(page, lambda: h.click_char(page, "bleu", 1))
    page.keyboard.press("Escape")
    expect(h.zone(page)).to_have_count(0)
    seen["block closed"] = _press(page, image)
    assert seen == {"no tool": False, "tool, no block": False, "field of the panel": False,
                    "open block": True, "block closed": False}
