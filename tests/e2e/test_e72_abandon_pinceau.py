"""Step 72, point 3, pinceau.js: the format painter loaded, a case of « Texte » pushed by a finger on
its grip past the edge of the page, then a second finger: the gesture is given up, the case is back
at its place, nothing is painted, and the painter stays loaded.

Recipe: .claude/conv/editeur-pdf/recettes/72.md, point 3: when a second finger lands, the gesture of
one finger in progress stops « sans rien poser, déplacer ni sélectionner de plus ». The rule of the
step: a mouseup marked noTap gives back the state of before and writes nothing. The grip is where
the painter meets a gesture the bridge takes and gives up: a finger slid on the frame of a case is
a scroll of the browser (pointercancel), never given up by the bridge. B06
(``test_e72_b06_pinceau_charge_un_pincement_parti_de``) was a short slide; here a push past the edge,
with the place of the case and the state of the painter read too. The fingers are Chromium's.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e27_pinceau_texte import AREA, arm, bar, brush, click_char, lay, spans
from test_e71_glisser_au_doigt import centre, finger_page, open_doc  # noqa: F401
from test_e72_b07_un_cadre_de_texte_pousse_au import _one_then_two
from test_e72_pincer import zoom


def _place(page, case):
    """The case in fractions of its page, which the zoom does not change."""
    return page.evaluate("""(c) => {
        const i = c.getBoundingClientRect();
        const p = document.querySelector(".page-slot[data-page='0']").getBoundingClientRect();
        return [(i.left - p.left) / p.width, (i.top - p.top) / p.height];
    }""", case.element_handle())


def test_a_case_pushed_by_its_grip_with_the_painter_loaded_then_given_up_is_as_before(finger_page, ui):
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
    before = _place(page, second)
    s = page.locator(".page-slot[data-page='0']").bounding_box()
    g = centre(second.locator(".e03-grip").bounding_box())
    # precondition, read apart: the push of 200 px passes the left edge of the page
    assert g[0] - 200 < s["x"], (g, s)
    zoom0 = zoom(page)
    _one_then_two(page, g, (g[0] - 200, g[1] + 10))
    assert zoom(page) > zoom0 * 1.5, (zoom0, zoom(page))
    got = spans(second)
    assert got == shown, (shown, got)
    after = _place(page, second)
    assert all(abs(x - y) < 0.005 for x, y in zip(before, after)), (before, after)
    # nothing used up: the painter loaded once is still loaded
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
