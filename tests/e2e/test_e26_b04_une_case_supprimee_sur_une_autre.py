"""Step 26, defect of the validator (ergonomics, tour 1): a new case removed on another page than the
one shown comes back out of sight by Ctrl+Z (recette 26, point 7).

Defect: a case laid on page 2, selected, removed by Suppr; the user goes to page 1, then Ctrl+Z.
The case comes back on page 2, hidden, while the view stays on page 1: nothing changes on the
screen, no message, yet the panel shows « Texte ajouté, page 2 » and its « Valider », and the
hidden case carries the class of the active case (step 21, B03: a hidden case is never active).
A second Ctrl+Z, pressed because the first seemed to do nothing, undoes the history of the document.

Expected: after Ctrl+Z the case given back is in sight (the view goes to its page), or nothing
shows a case out of sight as active.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e26_suppr_case as S


def test_ctrl_z_gives_back_a_case_of_another_page_in_sight(page, ui):
    page.set_viewport_size({"width": 1440, "height": 900})
    T._open(page, ui)
    T._go(page, 1)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Page deux")
    S.select(S.the_case(page, "Page deux"))
    page.keyboard.press("Delete")
    expect(page.locator(".e21-case")).to_have_count(0)
    T._go(page, 0)
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Control+z")
    try:
        expect(page.locator(".e21-case")).to_have_count(1)
    except AssertionError as e:
        raise RuntimeError("Ctrl+Z did not give the case back") from e
    page.wait_for_timeout(400)
    visible = page.locator(".e21-case:visible").count()
    hidden_active = page.locator(".e21-case.e21-active:not(:visible)").count()
    assert visible == 1 and hidden_active == 0, (
        f"case given back out of sight: visible {visible}, hidden and active {hidden_active}, "
        f"page shown {page.evaluate('Editor.state.page') + 1}")
