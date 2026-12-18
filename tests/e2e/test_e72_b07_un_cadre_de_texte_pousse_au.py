"""Step 72, point 3: a case of « Texte » pushed by a finger against the edge of the page, then given
up by a second finger, does not go back to its place but lands farther in the page.

Recipe: .claude/conv/editeur-pdf/recettes/72.md, point 3: when a second finger lands, the gesture of
one finger in progress stops « sans rien poser, déplacer ni sélectionner de plus ». The first finger
drags the grip « Déplacer » of a case 150 px to the left, past the left edge of the page (the case
stops at the edge); a second finger lands and the two pinch. Expected: the case is back where it was
before the first finger. Observed: the bridge sends the module a mousemove back to the press, which
the grip replays as a move by the whole distance from the edge, so the case ends some 15 % of the
page width to the right of its place. The fingers are Chromium's, as in ``test_e72_pincer``.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e71_glisser_au_doigt import AREA, centre, finger_page, open_doc, tap  # noqa: F401
from test_e72_pincer import touches, zoom


def _one_then_two(page, a, b, gap=120, spread=260) -> None:
    """A finger put at ``a`` and slid to ``b``; a second finger lands ``gap`` px right of ``b``; the
    two part to ``spread`` px; all are lifted."""
    touches(page, "touchStart", [a])
    for k in range(1, 9):
        touches(page, "touchMove", [(a[0] + (b[0] - a[0]) * k / 8, a[1] + (b[1] - a[1]) * k / 8)])
        page.wait_for_timeout(16)
    second = (b[0] + gap, b[1])
    touches(page, "touchStart", [b, second])
    for k in range(1, 11):
        d = (spread - gap) * k / 10 / 2
        touches(page, "touchMove", [(b[0] - d, b[1]), (second[0] + d, second[1])])
        page.wait_for_timeout(20)
    touches(page, "touchEnd", [])
    page.wait_for_timeout(300)


def _place(page):
    """The case in fractions of its page, which the zoom does not change."""
    return page.evaluate("""() => {
        const i = document.querySelector('.e21-case').getBoundingClientRect();
        const p = document.querySelector(".page-slot[data-page='0']").getBoundingClientRect();
        return [(i.left - p.left) / p.width, (i.top - p.top) / p.height];
    }""")


def test_a_case_pushed_against_the_edge_then_given_up_by_a_second_finger_goes_back(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    ui.command(page, "Texte").click()
    s = page.locator(".page-slot[data-page='0']").bounding_box()
    tap(page, s["x"] + 60, s["y"] + 120)
    expect(page.get_by_label(AREA)).to_be_visible()
    page.get_by_label(AREA).fill("Bord")
    before = _place(page)
    g = centre(page.locator(".e21-case .e03-grip").first.bounding_box())
    # precondition, read apart: the push of 150 px passes the left edge of the page
    assert g[0] - 150 < s["x"], (g, s)
    zoom0 = zoom(page)
    _one_then_two(page, g, (g[0] - 150, g[1] + 10))
    assert zoom(page) > zoom0 * 1.5, (zoom0, zoom(page))
    after = _place(page)
    assert all(abs(x - y) < 0.005 for x, y in zip(before, after)), (before, after)
