"""Step 29, validator (ergonomics): a field chosen by a click stays chosen while the write of the
previous field ends.

Defect: in « Préparer », a field A is moved by the arrows (or has a property typed), then the user
clicks a field B before the write of A has ended (the arrows are written 700 ms after the last
one). B is shown chosen and takes the focus; when the reply of the write of A comes back,
formprep.js (send: ``selected = reply.field.xref``) chooses A again: the orange frame, the handles
and the panel go back to A while the focus stays on B, and Suppr then deletes A, the field the user
did not choose.

Expected (recette 29, points 9 and 10): the field chosen is the last one clicked; Suppr deletes it,
never another one.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
LAYER = "#formprep-layer"


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return round(box["x"] + x * s), round(box["y"] + y * s)


def _create(page, label, x, y):
    count = len(_fields(page))
    page.locator(TYPES).get_by_role("button", name=label, exact=True).click()
    page.mouse.click(*_at(page, x, y))
    page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then(d => d.fields.length === n)",
                           arg=count + 1)


def _click_box(page, name):
    box = page.locator(f'{LAYER} .e29-field[data-name="{name}"]')
    expect(box).to_be_visible()
    # the layer is drawn again when the list of the fields is read: the frame seen may be replaced
    # before its place is read, and the place then comes back empty (closure of step 41 and a net
    # of step 46, 2026-11-27). The place is read again until the frame of the moment gives one.
    b = None
    for _ in range(50):
        b = box.bounding_box()
        if b:
            break
        page.wait_for_timeout(100)
    if not b:
        raise RuntimeError(f"precondition: the frame of {name} never gave its place")
    page.mouse.click(round(b["x"] + 20), round(b["y"] + b["height"] / 2))


def _chosen(page):
    return page.evaluate("(() => { const s = document.querySelector('#formprep-layer .e29-sel');"
                         " return s ? s.dataset.name : null; })()")


def test_the_field_clicked_stays_chosen_and_suppr_deletes_it(page, ui):
    ui.open_bytes(page, "deux.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "deux.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    _create(page, "Texte", 60, 60)
    _create(page, "Texte", 60, 200)
    names = sorted(f["name"] for f in _fields(page))
    if names != ["Texte1", "Texte2"]:
        raise RuntimeError(f"precondition: two text fields expected, read {names}")

    _click_box(page, "Texte1")
    page.wait_for_function("document.querySelector('#formprep-layer .e29-sel')?.dataset.name === 'Texte1'")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    # B clicked while the arrows of A are not yet written
    _click_box(page, "Texte2")
    page.wait_for_function("document.querySelector('#formprep-layer .e29-sel')?.dataset.name === 'Texte2'")
    # the move of A is written (700 ms after the last arrow), its reply has come back
    page.wait_for_function(
        "Editor.api('/api/formprep/fields').then(d => d.fields.some(f => f.name === 'Texte1' && f.rect[0] > 60))")
    page.wait_for_timeout(800)
    assert _chosen(page) == "Texte2", "the field clicked last is no longer the one chosen"

    page.keyboard.press("Delete")
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    assert [f["name"] for f in _fields(page)] == ["Texte1"], "Suppr deleted another field than the one clicked"
