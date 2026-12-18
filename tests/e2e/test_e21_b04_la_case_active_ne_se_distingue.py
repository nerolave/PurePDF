"""Defect (ergonomics pass, step 21, turn 1): among several open cases, the active one is not seen.

Two cases are open on page 1. Whichever is active (the last clicked, the one whose formatting the panel
shows, the one Ctrl+Entrée outside a field validates), both have exactly the same look: the same
orange outline, the same grip « Déplacer », the same field (its focus ring is removed), the same class.
Only the blinking caret tells them apart, and it is gone once the focus leaves the field, while
Ctrl+Entrée and the panel still act on the active case (recette 21, points 2 and 3).

Expected: the active case is marked apart from the other open cases (outline, shadow, border,
background or a class of its own), with or without the focus in its field.
"""

from __future__ import annotations

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C

LOOK = """(el) => { const keys = ['outlineColor', 'outlineWidth', 'outlineStyle', 'boxShadow', 'borderTopColor',
    'borderTopWidth', 'backgroundColor', 'opacity'];
  const t = el.querySelector('.e27-input'); const a = getComputedStyle(el), b = getComputedStyle(t);
  return [el.className, keys.map((k) => a[k]).join('|'), keys.map((k) => b[k]).join('|')]; }"""


class Precondition(Exception):
    pass


def test_the_active_case_looks_apart_from_the_other_open_case(page, ui):
    C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Premiere")
    C.fmt(page).get_by_label("Taille").fill("20")
    C.lay(page, 0.2, 0.5, "Seconde")
    first, second = page.locator(C.CASE).nth(0), page.locator(C.CASE).nth(1)
    first.get_by_label(T.AREA).click()
    # precondition, read apart: the first case is the active one (the panel shows its size)
    if C.fmt(page).get_by_label("Taille").input_value() != "20":
        raise Precondition("the first case is not the active one")
    looks = (first.evaluate(LOOK), second.evaluate(LOOK))
    assert looks[0] != looks[1], ("the active case and the other open case look the same: " + str(looks[0]))
