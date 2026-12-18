"""Step 24, ergonomics: the pill of the tool cuts its own message « Pinceau chargé : ouvrez un
bloc puis cliquez sur un mot » (recipe point 11).

Defect: the painter loaded, the block closed by « Annuler », the pill of « Modifier la ligne »
or « Modifier le paragraphe » shows the waiting message on one line with an ellipsis: at 1024
pixels wide it reads « Pinceau chargé : ouvrez un bloc puis cliqu… », the gesture to make
(click on a word) is cut off.

Expected: the whole message can be read in the pill, at 1024 pixels wide as at 1440.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e24_pinceau_page as h

_HINT = """() => { const s = document.querySelector('#tool-pill > span');
  return {text: s.textContent, sw: s.scrollWidth, cw: s.clientWidth}; }"""


def test_waiting_message_of_the_pill_is_not_cut(page, ui):
    cut = []
    for mode, size in (("Modifier la ligne", {"width": 1024, "height": 720}),
                       ("Modifier le paragraphe", {"width": 1024, "height": 720}),
                       ("Modifier le paragraphe", {"width": 1440, "height": 900})):
        page.set_viewport_size(size)
        if not page.evaluate("!!(window.Editor && Editor.state.doc)"):
            h.open_doc(page, ui)
        h.tool(page, ui, mode)
        h.open_block(page, 0, "Une phrase", line=0 if mode == "Modifier la ligne" else None)
        h.click_char(page, "bleu", 1)
        h.brush(page).click()
        page.get_by_role("button", name="Annuler", exact=True).click()
        expect(h.zone(page)).to_have_count(0)
        got = page.evaluate(_HINT)
        if got["text"] != h.WAITING:  # the decor: the pill tells the painter waits
            raise RuntimeError(f"the pill does not hold the waiting message: {got!r}")
        if got["sw"] > got["cw"] + 1:
            cut.append((mode, size["width"], got))
        page.keyboard.press("Escape")  # release the painter
        page.keyboard.press("Escape")  # leave the tool
    assert cut == [], cut
