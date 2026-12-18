"""Step 26, defect of the validator (ergonomics, tour 1): Ctrl+Y just after Ctrl+Z does not remove
the new case again (recette 26, point 7: « Ctrl+Y juste après la supprime de nouveau »).

Defect: Ctrl+Z gives the case back with the caret in its field; Ctrl+Y pressed just after goes to
the undo of the typing of that field (nothing to redo) and the case stays. Only a click elsewhere
or on « Rétablir » removes it again; the kept test of the step blurs the field before Ctrl+Y.

Expected: case selected, Suppr, Ctrl+Z, Ctrl+Y at once, without any other gesture: the case is
removed again.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e26_suppr_case as S


def test_ctrl_y_just_after_ctrl_z_removes_the_new_case_again(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Encore")
    S.select(S.the_case(page, "Encore"))
    page.keyboard.press("Delete")
    expect(page.locator(".e21-case")).to_have_count(0)
    page.keyboard.press("Control+z")
    try:
        expect(page.locator(".e21-case")).to_have_count(1)
    except AssertionError as e:
        raise RuntimeError("Ctrl+Z did not give the case back") from e
    page.keyboard.press("Control+y")
    page.wait_for_timeout(500)
    assert C.shown_cases(page) == [], (
        f"Ctrl+Y just after Ctrl+Z left the case {C.shown_cases(page)}, focus on "
        f"{page.evaluate('document.activeElement.tagName')}")
