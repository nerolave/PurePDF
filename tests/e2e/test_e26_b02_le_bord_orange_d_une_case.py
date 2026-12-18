"""Step 26, defect of the validator (ergonomics, tour 1): the edge of the frame of a case does not
select it (recette 26, point 1; « le cadre » is its edge and its grip « Déplacer »).

Defect: the orange frame seen around a case is a CSS outline drawn outside the box of the case,
which takes no click: a click on it lands on the page image under it. « Texte » armed, it lays a
new case next to the one aimed at; the case is not selected. Only the grip « Déplacer » selects.
The guide (« son bord ou sa poignée ») and the line of help (« clic sur son cadre ») say otherwise.

Expected: a click in the middle of the orange line of the frame selects the case (the focus on
the case itself) and lays no new case.
"""

from __future__ import annotations

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e26_suppr_case as S


def test_a_click_on_the_orange_edge_of_a_case_selects_it(page, ui):
    page.set_viewport_size({"width": 1440, "height": 900})
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Bord")
    case = S.the_case(page, "Bord")
    box = case.bounding_box()
    style = case.evaluate("""(e) => { const s = getComputedStyle(e);
        return [s.outlineStyle, parseFloat(s.outlineWidth), parseFloat(s.outlineOffset)]; }""")
    if style[0] == "none" or style[1] < 2:
        raise RuntimeError(f"the case shows no orange frame of at least 2 px: {style}")
    # the middle of the orange line, on the left edge, at mid height
    x = int(round(box["x"] - style[2] - style[1] / 2))
    y = int(round(box["y"] + box["height"] / 2))
    page.mouse.click(x, y)
    page.wait_for_timeout(400)
    count = page.locator(".e21-case").count()
    focused = page.evaluate(f"document.activeElement === document.querySelector('.e21-case[data-case=\"{case.get_attribute('data-case')}\"]')")
    assert count == 1 and focused, (
        f"a click on the orange edge at ({x}, {y}) laid {count - 1} new case(s), case selected: {focused}")
