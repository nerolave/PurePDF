"""Defect (ergonomics pass, step 21, turn 1): with the keyboard alone, the panel « Mise en forme » keeps
showing the formatting of the case left by Tab, not of the case that now has the focus.

Two cases are open on page 1: « Alpha » (size 20) then « Beta » (size 12). The focus in « Alpha », Tab
puts it in the field of « Beta »: Ctrl+Entrée then validates « Beta » (the case with the focus), but the
panel still shows « Alpha » (Taille 20), and its « Valider » and its controls still act on « Alpha ».
Recette 21, point 2: the panel shows and changes the formatting of the active case, the one that has
the focus or the last click.

Expected: once the focus is in the field of « Beta », the panel shows the formatting of « Beta »
(Taille 12).
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C


class Precondition(Exception):
    pass


def _focused_case(page):
    return page.evaluate("""() => { const e = document.activeElement; const c = e && e.closest('.e21-case');
        return c && e.matches('.e27-input') ? e.value : null; }""")


def test_tab_into_another_case_shows_its_formatting_in_the_panel(page, ui):
    C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    alpha = C.lay(page, 0.2, 0.2, "Alpha")
    C.fmt(page).get_by_label("Taille").fill("20")
    beta = C.lay(page, 0.2, 0.6, "Beta")
    size = C.fmt(page).get_by_label("Taille")
    # precondition, read apart: each case has its own size, shown by a click
    beta.click()
    if size.input_value() != "12":
        raise Precondition("Beta was expected at size 12, the panel shows " + size.input_value())
    alpha.click()
    expect(size).to_have_value("20")
    # the keyboard alone: Tab from Alpha to Beta
    page.keyboard.press("Tab")
    if _focused_case(page) != "Beta":
        raise Precondition("Tab did not put the focus in the field of Beta: " + str(_focused_case(page)))
    page.wait_for_timeout(300)
    assert size.input_value() == "12", (
        "the focus is in the case Beta (size 12) but the panel still shows the formatting of Alpha "
        "(Taille " + size.input_value() + "): its controls and its « Valider » act on a case without the focus")


def test_the_case_with_the_focus_is_the_one_the_panel_and_the_keys_act_on(page, ui):
    """The whole contract of B03 (one notion of the active case, overlay.js setActive): Shift+Tab
    gives the panel back to the case left, « Valider » of the panel then validates the case with
    the focus alone, and a case hidden by a change of page is no longer the one the panel shows."""
    C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Alpha")
    C.fmt(page).get_by_label("Taille").fill("20")
    C.lay(page, 0.2, 0.6, "Beta")
    size = C.fmt(page).get_by_label("Taille")
    expect(size).to_have_value("12")
    page.keyboard.press("Shift+Tab")
    assert _focused_case(page) == "Alpha", _focused_case(page)
    expect(size).to_have_value("20")
    active = page.locator(C.CASE + ".e21-active")
    expect(active).to_have_count(1)
    expect(active.get_by_label(T.AREA)).to_have_js_property("value", "Alpha")
    page.keyboard.press("Tab")
    assert _focused_case(page) == "Beta", _focused_case(page)
    expect(size).to_have_value("12")
    expect(active.get_by_label(T.AREA)).to_have_js_property("value", "Beta")
    # « Valider » of the panel validates Beta, the case with the focus, and Alpha stays open
    C.fmt(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    assert C.shown_cases(page) == ["Alpha"]
    assert [o["settings"]["text"] for o in C.editable(page)] == ["Beta"]
    # the focus back in Alpha: the panel shows it; another page hides it, the panel lets it go
    page.locator(C.CASE).first.get_by_label(T.AREA).focus()
    expect(size).to_have_value("20")
    T._go(page, 1)
    expect(C.fmt(page)).to_have_count(0)
    expect(active).to_have_count(0)
    page.keyboard.press("Control+Enter")
    page.wait_for_timeout(300)
    assert [o["settings"]["text"] for o in C.editable(page)] == ["Beta"], "Ctrl+Entrée acted on a hidden case"
    # back on its page, Alpha is still open with its text and its size, active again by the focus
    T._go(page, 0)
    assert C.shown_cases(page) == ["Alpha"]
    page.locator(C.CASE).first.get_by_label(T.AREA).focus()
    expect(size).to_have_value("20")
