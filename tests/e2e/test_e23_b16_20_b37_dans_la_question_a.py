"""Step 23, B16 (B37 of step 20): the default button of the question of the texts is not marked.

Defect (step 20): in the question with three choices, the button that takes the focus and Entrée
(then « Revenir ») was a grey text without frame while another button carried the accent; opened
with the mouse, no ring showed which button had the focus (the ring came only from the keyboard).

Expected (recette 23, point 9): the default button of the question carries the accent and a
visible focus, whatever opened the question. Since step 21 (commit 568a21b) the question is
« Appliquer les textes en attente ? » with « Oui », « Non » and « Annuler »; this test asks it of
its default button, opened with the mouse, in both themes.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C

DIALOG = "#input-dialog"
STYLE = """(b) => { const s = getComputedStyle(b); return {
    text: b.textContent.trim(), primary: b.classList.contains('primary'), background: s.backgroundColor,
    outline: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2 ? s.outlineColor : null,
    ring: s.boxShadow !== 'none' ? s.boxShadow : null }; }"""


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_default_button_has_the_accent_and_a_visible_focus_opened_with_the_mouse(page, ui, theme):
    C.confirms(page)
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "En cours")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()  # a mouse click opens the question
    expect(page.locator(DIALOG)).to_be_visible()
    focused = page.locator(f"{DIALOG} button:focus")
    expect(focused).to_have_count(1)
    got = focused.evaluate(STYLE)
    assert got["primary"], f"the default button « {got['text']} » does not carry the accent: {got}"
    assert got["outline"] or got["ring"], f"no visible focus on the default button opened with the mouse: {got}"
    page.keyboard.press("Escape")
