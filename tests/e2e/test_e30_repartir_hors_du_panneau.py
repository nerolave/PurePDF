"""Step 30, ergonomics validator round 1: the buttons « Aligner » and « Répartir » leave the panel.

Defect: with three fields chosen in « Préparer », the panel shows its groups « Aligner » and
« Répartir » as two columns of buttons wider than the panel. At 1440 px « Répartir verticalement »
ends 40 px past the right edge of the side panel, at 1024 px 76 px past it, and the right column of
« Aligner » 4 px past it: the labels are cut, and a click on « Répartir verticalement » scrolls the
whole body of the task sideways, which cuts the left of the title, of the bar of types and of every
line.

Expected (recette 30, point 15, style of the application: the panels of the application): every
button of the panel of a selection lies inside the side panel, at 1440 and at 1024 px, and a click
on one leaves the body of the task where it was. Any layout that keeps them inside passes.
"""

from __future__ import annotations

import pymupdf
import pytest

MODE = '[role=group][aria-label="Partie du formulaire"]'
PROPS = "#panel-form .e29-props"


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for name, rect in (("a", (100, 100, 200, 122)), ("b", (130, 200, 230, 222)), ("c", (160, 330, 260, 352))):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(rect)
        page.add_widget(w)
    data = doc.tobytes()
    doc.close()
    return data


def _outside(page):
    return page.evaluate("""() => {
      const side = document.querySelector('#side').getBoundingClientRect();
      return [...document.querySelectorAll('#panel-form .e29-props .e30-grid button')]
        .map((b) => [b.innerText.trim(), b.getBoundingClientRect()])
        .filter(([, r]) => r.left < side.left - 0.5 || r.right > side.right + 0.5)
        .map(([t, r]) => [t, Math.round(r.left), Math.round(r.right), Math.round(side.left), Math.round(side.right)]);
    }""")


@pytest.mark.parametrize("width", [1440, 1024])
def test_the_buttons_of_a_selection_stay_inside_the_panel(page, ui, width):
    page.set_viewport_size({"width": width, "height": 900})
    ui.open_bytes(page, "trois.pdf", _pdf())
    ui.wait_open(page, "trois.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.wait_for_function("document.querySelectorAll('.e29-field').length === 3")
    page.locator('.e29-field[data-name="a"]').click()
    page.locator('.e29-field[data-name="b"]').click(modifiers=["Shift"])
    page.locator('.e29-field[data-name="c"]').click(modifiers=["Shift"])
    page.wait_for_function("document.querySelectorAll('#panel-form .e29-props .e30-grid button').length === 8")
    if "3 champs sélectionnés" not in page.locator(PROPS).inner_text():
        raise RuntimeError("precondition: the panel is the one of a selection of three fields")
    assert _outside(page) == [], _outside(page)
    page.locator(PROPS).get_by_role("button", name="Répartir verticalement", exact=True).click()
    page.wait_for_timeout(500)
    assert page.evaluate("document.getElementById('task-body').scrollLeft") == 0
