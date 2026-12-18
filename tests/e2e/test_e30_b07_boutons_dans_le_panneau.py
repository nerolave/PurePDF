"""Step 30, B07: no control of the panel of « Préparer » leaves the side panel.

Recette 30, point 15 and the style of the application: every button, field and list of the panel
lies inside the side panel (#side), at 1440 and at 1024 px wide, in the light and the dark theme,
for each state of « Préparer » that step 30 adds: one field chosen (« Créer N copies »), two then
three fields chosen (Aligner, Répartir), « Ordre de tabulation », « Détecter les champs ». A click on
each command of a selection leaves the body of the task where it was (no scroll sideways). The
validator's test (test_e30_repartir_hors_du_panneau.py) reads the buttons of the selection only;
this one closes the category.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

MODE = '[role=group][aria-label="Partie du formulaire"]'
PROPS = "#panel-form .e29-props"


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((40, 96), "Nom :", fontsize=11)
    page.draw_line((300, 400), (500, 400), width=0.5)
    page.insert_text((240, 396), "Ville :", fontsize=11)
    for name, rect in (("a", (100, 100, 200, 122)), ("b", (130, 200, 230, 222)), ("c", (160, 330, 260, 352))):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(rect)
        page.add_widget(w)
    data = doc.tobytes()
    doc.close()
    return data


def _outside(page, state):
    """Each visible control of the panel of the form not inside #side, and a sideways scroll of the body."""
    return page.evaluate("""(state) => {
      const side = document.querySelector('#side').getBoundingClientRect();
      const out = [...document.querySelectorAll('#panel-form button, #panel-form input, #panel-form select')]
        .filter((b) => b.getClientRects().length && getComputedStyle(b).visibility !== 'hidden')
        .map((b) => [b.innerText.trim() || b.getAttribute('aria-label') || b.title || b.name || b.tagName,
                     b.getBoundingClientRect()])
        .filter(([, r]) => r.left < side.left - 0.5 || r.right > side.right + 0.5)
        .map(([t, r]) => [state, document.documentElement.dataset.theme, t, Math.round(r.left), Math.round(r.right),
                          Math.round(side.left), Math.round(side.right)]);
      const body = document.getElementById('task-body');
      if (body.scrollLeft !== 0) out.push([state, 'task-body scrolled', body.scrollLeft]);
      return out;
    }""", state)


def _both_themes(page, state, found):
    for _ in range(2):
        found += _outside(page, state)
        before = page.evaluate("document.documentElement.dataset.theme")
        page.locator("#btn-theme").click()
        expect(page.locator("html")).not_to_have_attribute("data-theme", before)


def _choose(page, names):
    page.keyboard.press("Escape")
    page.locator(f'.e29-field[data-name="{names[0]}"]').click()
    for name in names[1:]:
        page.locator(f'.e29-field[data-name="{name}"]').click(modifiers=["Shift"])


@pytest.mark.parametrize("width", [1440, 1024])
def test_every_control_of_preparer_stays_inside_the_panel(page, ui, width):
    page.set_viewport_size({"width": width, "height": 900})
    ui.open_bytes(page, "trois.pdf", _pdf())
    ui.wait_open(page, "trois.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.wait_for_function("document.querySelectorAll('.e29-field').length === 3")
    found: list = []
    _both_themes(page, "preparer", found)
    _choose(page, ["a"])
    expect(page.locator(PROPS)).to_contain_text("Créer")
    _both_themes(page, "one field", found)
    _choose(page, ["a", "b"])
    expect(page.locator(PROPS)).to_contain_text("2 champs sélectionnés")
    _both_themes(page, "two fields", found)
    _choose(page, ["a", "b", "c"])
    page.wait_for_function("document.querySelectorAll('#panel-form .e29-props .e30-grid button').length === 8")
    _both_themes(page, "three fields", found)
    for name in page.locator(f"{PROPS} .e30-grid button").all_inner_texts():
        # the selection stays chosen after each command, whose fields may now lie on each other
        page.wait_for_function("document.querySelectorAll('#panel-form .e29-props .e30-grid button').length === 8")
        page.locator(PROPS).get_by_role("button", name=name.strip(), exact=True).click()
        page.wait_for_timeout(300)
        found += _outside(page, "after " + name.strip())
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Ordre de tabulation", exact=True).click()
    expect(page.locator("#panel-form .e30-tabs")).to_be_visible()
    _both_themes(page, "tab order", found)
    page.get_by_role("button", name="Ordre de tabulation", exact=True).click()
    page.get_by_role("button", name="Détecter les champs", exact=True).click()
    expect(page.locator("#panel-form .e30-found")).to_be_visible()
    _both_themes(page, "detect", found)
    assert found == []
