"""Step 65, B09 (recipe point 12, origin 46/B09): after a rotation, the page comes back to the
field aimed at when the rotation took it out of the view.

A rotation rebuilds both sides of the form; the field aimed at stays aimed at (step 46, point 9),
but the page scrolled to it only when the field became the field aimed at: after two quarter turns
« nom », aimed at from the panel, stayed marked at y 876 to 896 in a window of 800 (step 46,
measured by the API). The gesture here is a real one: the two rotations made in « Pages » and
undone, then the check box « accord » aimed at on the page, then Ctrl+Y twice (a check box of the
page leaves Ctrl+Y to « Rétablir », formulaire.js). « Rétablir » clicked from the bar takes the
caret away from the form, which ends the field aimed at: that case has nothing to bring back.
Expected: the field aimed at is in the part of the page area that is seen.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f
from test_e46_champ_vise import _key, _open, _page_ctl, _settle

SEEN = """(key) => {
  const c = document.querySelector('#form-layer [data-key="' + key + '"]');
  if (!c) return null;
  const el = c.closest('.e08f-box') || c;
  const r = el.getBoundingClientRect(), v = document.getElementById('viewer').getBoundingClientRect();
  return {on: el.classList.contains('e46-on'), field: [r.top, r.bottom], view: [v.top, v.bottom],
          seen: r.top >= v.top - 1 && r.bottom <= v.bottom + 1};
}"""


def _revision(page):
    return page.evaluate("Editor.state.doc.revision")


def _by(page, gesture):
    before = _revision(page)
    gesture()
    page.wait_for_function("(r) => Editor.state.doc && Editor.state.doc.revision !== r", arg=before)


def test_after_a_rotation_the_page_comes_back_to_the_field_aimed_at(page, ui):
    page.set_viewport_size({"width": 1280, "height": 720})
    _open(page, ui, f.kinds_pdf(), panel=False)
    for _ in range(2):
        _by(page, lambda: ui.click_command(page, "Tourner à droite"))
    for _ in range(2):
        _by(page, lambda: page.locator("#btn-undo").click())
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")
    nom = _key(page, "accord")
    _page_ctl(page, nom).focus()
    _settle(page)
    for _ in range(2):
        _by(page, lambda: page.keyboard.press("Control+y"))
    page.wait_for_function("document.getElementById('page-image').complete")
    expect(page.locator(f'#form-layer [data-key="{nom}"]')).to_have_count(1)
    page.wait_for_timeout(300)
    _settle(page)
    got = page.evaluate(SEEN, nom)
    # the rotation put « accord » under the bottom of the page area of 720 px (780 to 796 at 800)
    assert got and got["on"], f"precondition: « accord » is still the field aimed at after the rotations: {got}"
    assert got["seen"], f"the field aimed at is out of the view after the rotation: {got}"
