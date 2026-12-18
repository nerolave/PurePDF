"""Step 25, ergonomics pass of tour 1: « Zoom avant » reached its bound by the keyboard drops the focus.

Defect: since B04 (01/B09) a zoom button with no step left in its direction is disabled
(core.js renderHeader). A user who zooms with the keyboard (focus on « Zoom avant », Entrée
pressed until 800 %) sees the button disabled under the focus: the focus leaves the button and
falls on the body of the page. No focus ring is left anywhere, the next Entrée does nothing, and
the user must guess where the focus went. « Zoom arrière » at 25 % does the same.

Expected: the keyboard focus does not fall on the body when the zoom reaches its bound from the
keyboard; it stays on a control of the zoom pill (the other zoom button, or the button itself
kept focusable), so that the user keeps going from where he was.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs


class Precondition(Exception):
    """A step before the assertion failed: not the reported defect."""


ACTIVE = "document.activeElement && document.activeElement !== document.body ? (document.activeElement.id || document.activeElement.tagName) : 'BODY'"


def test_the_focus_stays_in_the_zoom_pill_at_800(page, ui):
    ui.open_bytes(page, "simple.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "simple.pdf", 1)
    factor = page.get_by_label("Facteur de zoom", exact=True)
    zoom_in = page.get_by_role("button", name="Zoom avant", exact=True)
    zoom_in.focus()
    if page.evaluate(ACTIVE) != "btn-zoom-in":
        raise Precondition("the focus is not on « Zoom avant » before the keys")
    for _ in range(6):  # 100 -> 125 -> 150 -> 200 -> 300 -> 400 -> 600 %
        page.keyboard.press("Enter")
        page.wait_for_timeout(150)
    try:
        expect(factor).to_have_text("600 %")
    except AssertionError as exc:
        raise Precondition(f"the keyboard did not bring the zoom to 600 %: {exc}") from None
    if page.evaluate(ACTIVE) != "btn-zoom-in":
        raise Precondition("the focus left « Zoom avant » before its bound")

    page.keyboard.press("Enter")  # 800 %, the last step
    expect(factor).to_have_text("800 %")
    page.wait_for_timeout(200)
    where = page.evaluate(ACTIVE)
    assert where != "BODY", (
        "at 800 % reached by Entrée on « Zoom avant », the keyboard focus fell on the body of the "
        "page (the disabled button lost it): no focus ring is left, the next key goes nowhere")


# The same rule for every button of a pair that the header disables under the focus (tour 2):
# « Zoom arrière » at 25 % hands the focus to « Zoom avant », the last « Annuler » to « Rétablir ».
def test_zoom_out_at_25_hands_the_focus_to_zoom_in(page, ui):
    ui.open_bytes(page, "simple.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "simple.pdf", 1)
    factor = page.get_by_label("Facteur de zoom", exact=True)
    page.get_by_role("button", name="Zoom arrière", exact=True).focus()
    if page.evaluate(ACTIVE) != "btn-zoom-out":
        raise Precondition("the focus is not on « Zoom arrière » before the keys")
    for _ in range(3):  # 100 -> 75 -> 50 -> 25 %
        page.keyboard.press("Space")
        page.wait_for_timeout(150)
    try:
        expect(factor).to_have_text("25 %")
    except AssertionError as exc:
        raise Precondition(f"the keyboard did not bring the zoom to 25 %: {exc}") from None
    page.wait_for_timeout(200)
    assert page.evaluate(ACTIVE) == "btn-zoom-in"
    assert page.evaluate("document.activeElement.matches(':focus-visible')"), "no focus ring on « Zoom avant »"


def test_the_last_undo_hands_the_focus_to_redo(page, ui):
    ui.open_bytes(page, "simple.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "simple.pdf", 1)
    ui.click_command(page, "Tourner à droite")
    undo = page.locator("#btn-undo")
    try:
        expect(undo).to_be_enabled()
    except AssertionError as exc:
        raise Precondition(f"nothing to undo after the rotation: {exc}") from None
    undo.focus()
    page.keyboard.press("Enter")
    expect(undo).to_be_disabled()
    page.wait_for_timeout(200)
    assert page.evaluate(ACTIVE) == "btn-redo"
    assert page.evaluate("document.activeElement.matches(':focus-visible')"), "no focus ring on « Rétablir »"
