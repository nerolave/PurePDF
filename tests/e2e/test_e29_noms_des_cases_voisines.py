"""Step 29, validator (ergonomics): the names of two check boxes side by side stay readable in
« Préparer ».

Defect: two Case à cocher of the default size (14 x 14 points) posed 20 points apart on a line, as
in a row of answers. The name of each field is a label above its frame, wider than the field
(about 33 pixels for « Case1 » at 100 %, white-space nowrap); the label of the second covers the
end of the first, which reads « Cas ».

Expected (recette 29, point 3): each field is drawn « avec son nom », readable; the label of one
field never covers the label of another.
"""

from __future__ import annotations

import pytest
from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return round(box["x"] + x * s), round(box["y"] + y * s)


def test_names_of_two_boxes_side_by_side_do_not_cover_each_other(page, ui):
    ui.open_bytes(page, "cases.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "cases.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    for n, x in ((1, 100), (2, 120)):
        page.locator(TYPES).get_by_role("button", name="Case à cocher", exact=True).click()
        page.mouse.click(*_at(page, x, 100))
        page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then(d => d.fields.length === n)", arg=n)
    page.keyboard.press("Escape")  # nothing chosen: both drawn alike
    page.wait_for_function("!document.querySelector('#formprep-layer .e29-sel')"
                           " && document.querySelectorAll('#formprep-layer .e29-field').length === 2")
    labels = page.evaluate("""() => [...document.querySelectorAll('#formprep-layer .e29-field')].map(b => {
        const n = b.querySelector('.e29-name'); const r = n ? n.getBoundingClientRect() : null;
        return {name: b.dataset.name, rect: r && r.width && r.height ? [r.left, r.top, r.right, r.bottom] : null}; })""")
    shown = [label for label in labels if label["rect"]]
    if len(labels) != 2:
        raise RuntimeError(f"precondition: two fields drawn, read {labels}")
    for i, a in enumerate(shown):
        for b in shown[i + 1:]:
            ra, rb = a["rect"], b["rect"]
            overlap = min(ra[2], rb[2]) - max(ra[0], rb[0])
            overlap_y = min(ra[3], rb[3]) - max(ra[1], rb[1])
            assert overlap <= 0.5 or overlap_y <= 0.5, (
                f"the name of {b['name']} covers that of {a['name']} over {overlap:.1f} px: {labels}")
