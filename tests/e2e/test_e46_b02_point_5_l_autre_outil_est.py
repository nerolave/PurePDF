"""Step 46, B02: point 5 « un autre outil » is proven by a real tool of the bar, pressed by its button.

Defect: the test of point 5 in test_e46_champ_vise.py made up a button with aria-pressed="true"
put in `.toolbar` instead of pressing a real tool as the human does; nothing proved that pressing
a real tool takes the highlight away.

Expected (recette 46, point 5): a field aimed at is first shown on both sides; once a real tool of
the bar is pressed by its own button (« Cocher », « Texte »), no control of the page and no row of
the panel is shown as aimed at, and no tag is left; back in « Formulaire » with the tool still on,
a field taking the caret in the panel is shown on neither side (the layer of the page takes no
click while a tool is on).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

# A control of either side shown as aimed at: on the page the solid amber outline of 2 px of
# step 46 over an amber wash (class e46-on, whose look test_e46_champ_vise.py proves), in the
# panel the bar of its row; and the tag of the page.
MARKED_JS = """() => {
  const page = [...document.querySelectorAll('#form-layer [data-key]')].filter((c) => {
    const el = c.closest('.e08f-box') || c;
    const s = getComputedStyle(el);
    return el.classList.contains('e46-on') || (s.outlineStyle === 'solid' && s.outlineWidth === '2px');
  }).map((c) => c.dataset.key);
  const panel = [...document.querySelectorAll('#panel-form [data-key]')].filter((c) =>
    c.closest('.fr') && getComputedStyle(c.closest('.fr')).borderLeftStyle === 'solid').map((c) => c.dataset.key);
  const t = document.querySelector('.e46-tag');
  return {page: [...new Set(page)].sort(), panel: [...new Set(panel)].sort(),
          tag: !!t && !t.hidden && t.getClientRects().length > 0 ? t.textContent : null};
}"""


def _marked(page):
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")
    return page.evaluate(MARKED_JS)


def _open(page, ui):
    ui.open_bytes(page, "e46.pdf", f.kinds_pdf())
    ui.wait_open(page, "e46.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")


@pytest.mark.parametrize("tool", ["Cocher", "Texte"])
def test_a_real_tool_pressed_takes_the_highlight_away_from_both_sides(page, ui, tool):
    _open(page, ui)
    nom = page.locator("#form-layer").get_by_label("nom", exact=True)
    key = nom.get_attribute("data-key")
    nom.click()
    # precondition: the field is shown on both sides
    assert _marked(page) == {"page": [key], "panel": [key], "tag": "nom"}

    button = ui.command(page, tool)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#form-layer")).to_have_class("e08f-layer e08f-off")
    assert _marked(page) == {"page": [], "panel": [], "tag": None}

    # back in « Formulaire », the tool still on: a field taking the caret in the panel is not shown
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")
    # the tool stays on (its button is in the hidden panel of its task): the layer takes no click
    expect(page.locator("#form-layer")).to_have_class("e08f-layer e08f-off")
    page.locator(f'#panel-form [data-key="{key}"]').click()
    assert page.evaluate("document.activeElement.dataset.key") == key
    assert _marked(page) == {"page": [], "panel": [], "tag": None}
