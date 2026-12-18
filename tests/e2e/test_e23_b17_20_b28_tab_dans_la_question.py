"""Step 23, B17 (B28 of step 20): Tab in the question of the texts leaves the dialog once, on BODY.

Defect: the question open, Tab from the last button goes to BODY (outside the modal dialog, the
page staying inert) before coming back to the first button: one stop out of the dialog at each
turn, where nothing can be done and nothing shows where the focus is.

Expected (recette 23, point 9): the dialog keeps the focus without a detour; Tab and Maj+Tab go
round its buttons only. The same holds for every modal dialog of the application (the question of
saving at the closing, the password), which this test checks on the question of the texts.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C

DIALOG = "#input-dialog"
WHERE = """() => { const a = document.activeElement;
    const d = document.querySelector('#input-dialog');
    return !a || a === document.body ? 'BODY' : (d.contains(a) ? a.textContent.trim() : 'OUT:' + (a.id || a.tagName)); }"""


@pytest.mark.parametrize("key", ["Tab", "Shift+Tab"])
def test_tab_goes_round_the_buttons_of_the_question_only(page, ui, key):
    C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "En cours")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    expect(page.locator(DIALOG)).to_be_visible()
    buttons = page.locator(f"{DIALOG} button:visible").count()
    if buttons < 2:
        raise RuntimeError(f"precondition: the question shows {buttons} buttons")
    stops = [page.evaluate(WHERE)]
    for _ in range(2 * buttons + 1):
        page.keyboard.press(key)
        stops.append(page.evaluate(WHERE))
    assert all(s != "BODY" and not s.startswith("OUT:") for s in stops), f"{key} left the dialog: {stops}"
    assert len(set(stops)) == buttons, stops
    page.keyboard.press("Escape")
