"""Step 34, defect: back on a tab where a case of « Texte » was being typed, the focus is no longer in
the case: the keys typed next are lost (recette 34, point 4: each tab as it was left, cases of text
open).

In the second tab, « Ajouter », « Texte », a click on the page and « Bonjour » typed: the focus is in
the case. A click on the first tab, then on the second again: the case is still open with its text,
but the focus is on the page (#viewer), not in the case. Hidden, the iframe lost the focus of its
element, and on its return the host gives the focus to the page, not to the element that had it.
The user who goes on typing types into nothing; a Backspace to correct his text does nothing.

Expected: back on the tab, the focus is where it was left, in the case, and a key typed goes into it.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os

import pytest
from playwright.sync_api import expect

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _open, _pdf, _tab

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

VALUE = "e => e.value !== undefined ? e.value : e.innerText"
FOCUS = "() => document.activeElement ? document.activeElement.getAttribute('aria-label') || document.activeElement.id : null"


class Precondition(Exception):
    pass


def test_back_on_a_tab_the_focus_is_in_its_case_of_texte(browser, tmp_path):
    a = _pdf(tmp_path / "autre.pdf", 2, "autre")
    b = _pdf(tmp_path / "courrier.pdf", 2, "courrier")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        _tabs_b, frame = _open(page, b, 2)
        frame.get_by_role("navigation", name="Tâches").get_by_role("button", name="Ajouter", exact=True).click()
        frame.locator("#side").get_by_role("button", name="Texte", exact=True).click()
        box = frame.locator("#page-image").bounding_box()
        page.mouse.click(box["x"] + box["width"] * 0.3, box["y"] + box["height"] * 0.3)
        area = frame.get_by_label("Texte à ajouter")
        expect(area).to_be_visible()
        page.keyboard.type("Bonjour")
        if area.evaluate(VALUE) != "Bonjour" or frame.evaluate(FOCUS) != "Texte à ajouter":
            raise Precondition("the text was not typed in the case")
        try:
            _tab(page, "autre.pdf").click()
            page.wait_for_timeout(400)
            _tab(page, "courrier.pdf").click()
            page.wait_for_timeout(600)
            if area.count() != 1 or area.evaluate(VALUE) != "Bonjour":
                raise Precondition("the case of « Texte » was not kept open with its text")
            page.keyboard.type(" Paul")
            page.wait_for_timeout(300)
            assert area.evaluate(VALUE) == "Bonjour Paul", (
                f"the keys typed back on the tab were lost: case {area.evaluate(VALUE)!r}, "
                f"focus on {frame.evaluate(FOCUS)!r}")
        finally:
            # the case pending would ask at the closing of the window: the window is killed
            state["killed"] = True
            proc.kill()
