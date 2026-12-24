"""Step 98 (24/B05): the painter kept, a double click on the grip of a case of « Texte » applies the
copy twice: the first Ctrl+Z then changes nothing on the screen."""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e26_suppr_case as S

BOLD = "(e) => [...e.querySelectorAll('.e07-span')].map((s) => s.dataset.bold)"


def test_a_double_click_on_the_frame_is_one_step(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    S.lay_formatted(page, ui, 0.3, 0.3, "Riche")
    page.locator(S.CASE + " .e27-input").first.click()
    page.locator("#side .e24-paint").first.dblclick()
    C.lay(page, 0.3, 0.6, "Pauvre et long")
    case = S.the_case(page, "Pauvre et long")
    field = case.locator(".e27-input")
    assert field.evaluate(BOLD) == ["false"]
    case.get_by_text("Déplacer", exact=True).dblclick()
    expect(field.locator(".e07-span").first).to_have_attribute("data-bold", "true")
    page.keyboard.press("Escape")   # the painter is released, the case stays
    field.focus()
    page.keyboard.press("Control+z")
    page.wait_for_timeout(200)
    assert field.evaluate(BOLD) == ["false"]
