"""Step 26, defect of the validator (ergonomics, tour 1): of two new cases removed by Suppr one after
the other, only the last comes back; the first is lost (recette 26, point 7: the giving back holds
as long as no gesture changed the document).

Defect: case « Un » selected, Suppr; case « Deux » selected, Suppr. The document did not change.
Ctrl+Z gives « Deux » back; a second Ctrl+Z (out of a field) gives nothing, no message: « Un » and
its text are lost.

Expected: the second Ctrl+Z gives « Un » back, the document having not changed since its removal.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e26_suppr_case as S


def test_two_new_cases_removed_both_come_back_by_ctrl_z(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Un")
    C.lay(page, 0.3, 0.6, "Deux")
    revision = S.history(page)
    S.select(S.the_case(page, "Un"))
    page.keyboard.press("Delete")
    S.select(S.the_case(page, "Deux"))
    page.keyboard.press("Delete")
    expect(page.locator(".e21-case")).to_have_count(0)
    if S.history(page) != revision:
        raise RuntimeError("the history of the document changed during the two removals")
    page.keyboard.press("Control+z")
    try:
        expect(page.locator(".e21-case")).to_have_count(1)
    except AssertionError as e:
        raise RuntimeError("the first Ctrl+Z did not give « Deux » back") from e
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Control+z")
    page.wait_for_timeout(500)
    assert sorted(C.shown_cases(page)) == ["Deux", "Un"], C.shown_cases(page)


def test_ctrl_y_removes_them_again_in_order_and_a_new_suppr_clears_the_redo(page, ui):
    """The steps of the client are a history: Ctrl+Y removes the cases given back again, the last
    given back first; a Suppr after a Ctrl+Z clears the steps to redo, as any history does."""
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Un")
    C.lay(page, 0.3, 0.6, "Deux")
    revision = S.history(page)
    for text in ("Un", "Deux"):
        S.select(S.the_case(page, text))
        page.keyboard.press("Delete")
    expect(page.locator(".e21-case")).to_have_count(0)
    page.keyboard.press("Control+z")
    expect(page.locator(".e21-case")).to_have_count(1)
    page.keyboard.press("Control+z")
    expect(page.locator(".e21-case")).to_have_count(2)
    if S.history(page) != revision:
        raise RuntimeError("the history of the document changed while the cases came back")
    page.keyboard.press("Control+y")
    expect(page.locator(".e21-case")).to_have_count(1)
    assert C.shown_cases(page) == ["Deux"], "Ctrl+Y did not remove « Un », the last given back"
    page.keyboard.press("Control+y")
    expect(page.locator(".e21-case")).to_have_count(0)
    # « Deux » given back, then removed by a new Suppr: nothing is left to redo
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+z")
    expect(page.locator(".e21-case")).to_have_count(2)
    page.keyboard.press("Control+y")
    expect(page.locator(".e21-case")).to_have_count(1)
    S.select(S.the_case(page, "Deux"))
    page.keyboard.press("Delete")
    expect(page.locator(".e21-case")).to_have_count(0)
    expect(page.locator("#btn-redo")).to_be_disabled()
    page.keyboard.press("Control+y")
    page.wait_for_timeout(500)
    assert C.shown_cases(page) == [] and S.history(page) == revision
    page.keyboard.press("Control+z")
    expect(page.locator(".e21-case")).to_have_count(1)
    assert C.shown_cases(page) == ["Deux"]
