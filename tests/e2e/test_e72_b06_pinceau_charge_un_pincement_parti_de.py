"""Step 72, point 3: the painter loaded, a case of « Texte » dragged by its grip then given up by a
second finger, gets the copied format on its whole text.

Recipe: .claude/conv/editeur-pdf/recettes/72.md, point 3: when a second finger lands, the gesture of
one finger in progress stops « sans rien poser, déplacer ni sélectionner de plus ». The first finger
on the grip « Déplacer » of a case, the format painter loaded, slides a little; a second finger
lands and the two pinch. Expected: the case keeps its format (the pinch applies nothing). Observed:
the bridge ends the drag by a mouseup at the press, which pinceau.js takes for a click on the frame
and applies the copy to the whole text of the case. The fingers are Chromium's, as in
``test_e72_pincer``.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e27_pinceau_texte import AREA, arm, bar, brush, click_char, lay, spans
from test_e71_glisser_au_doigt import finger_page, open_doc  # noqa: F401
from test_e72_pincer import touches, zoom


def _pinch_after(page, a) -> None:
    """The first finger put at ``a`` and slid a little, then a second finger: a pinch that parts."""
    touches(page, "touchStart", [a])
    for k in range(1, 6):
        touches(page, "touchMove", [(a[0] + 8 * k, a[1] + 5 * k)])
        page.wait_for_timeout(16)
    b = (a[0] + 40, a[1] + 25)
    touches(page, "touchStart", [b, (b[0] + 100, b[1])])
    for k in range(1, 8):
        touches(page, "touchMove", [(b[0] - 5 * k, b[1]), (b[0] + 100 + 5 * k, b[1])])
        page.wait_for_timeout(20)
    touches(page, "touchEnd", [])
    page.wait_for_timeout(800)


def test_a_pinch_from_the_grip_of_a_case_with_the_painter_loaded_paints_nothing(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    arm(page, ui)
    first = lay(page, 0.2, 0.2, "Alpha fort")
    for _ in range(4):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    second = lay(page, 0.2, 0.5, "Beta mot final")
    click_char(page, first.get_by_role("textbox", name=AREA), "fort", 1)
    brush(page).click()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    shown = spans(second)
    # precondition, read apart: the second case holds no bold passage
    assert not any(s[3] for s in shown), shown
    grip = second.locator(".e03-grip")
    expect(grip).to_be_visible()
    g = grip.bounding_box()
    zoom0 = zoom(page)
    _pinch_after(page, (g["x"] + g["width"] / 2, g["y"] + g["height"] / 2))
    assert zoom(page) > zoom0 * 1.3, (zoom0, zoom(page))
    got = spans(second)
    assert got == shown, (shown, got)
