"""Step 30, ergonomics validator round 2: Ctrl+Z pressed right after a command of the selection undoes two steps.

Recette 30, point 15 (and 12, 16): each command of a selection (Aligner, Répartir) is one step
of the history, so one Ctrl+Z undoes it alone. A user clicks « Aligner à gauche » then
« Répartir verticalement », sees the result and presses Ctrl+Z: the focus is still on the
button just clicked. The keydown handler of the panel (formprep.js) clicks « Annuler » and the
handler of the document (core.js) undoes once more, the target being a button: both
« Répartir » and « Aligner » are undone, the message saying only « Opération annulée :
répartir 3 champs ». An earlier gesture is lost without a word.

Expected: one Ctrl+Z, wherever the focus is, undoes one step: the fields come back to where
« Aligner à gauche » left them. A precondition raises RuntimeError, never AssertionError.
"""

from __future__ import annotations

import pymupdf

MODE = '[role=group][aria-label="Partie du formulaire"]'


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for name, rect in (("a", (100, 100, 200, 122)), ("b", (130, 200, 230, 222)), ("c", (160, 400, 260, 422))):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(rect)
        page.add_widget(w)
    data = doc.tobytes()
    doc.close()
    return data


def _rects(page):
    return {f["name"]: f["rect"] for f in page.evaluate("Editor.api('/api/formprep/fields')")["fields"]}


def _until_changed(page, before, timeout=10.0):
    for _ in range(int(timeout * 10)):
        now = _rects(page)
        if now != before:
            page.wait_for_timeout(500)
            return _rects(page)
        page.wait_for_timeout(100)
    raise RuntimeError(f"precondition: the fields moved, still {before}")


def test_one_ctrl_z_after_a_command_of_the_panel_undoes_one_step(page, ui):
    ui.open_bytes(page, "trois.pdf", _pdf())
    ui.wait_open(page, "trois.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator('.e29-field[data-name="a"]').click()
    page.locator('.e29-field[data-name="b"]').click(modifiers=["Shift"])
    page.locator('.e29-field[data-name="c"]').click(modifiers=["Shift"])
    start = _rects(page)
    page.locator("#panel-form").get_by_role("button", name="Aligner à gauche").click()
    aligned = _until_changed(page, start)
    page.locator("#panel-form").get_by_role("button", name="Répartir verticalement").click()
    spread = _until_changed(page, aligned)
    if page.evaluate("document.activeElement.innerText.trim()") != "Répartir verticalement":
        raise RuntimeError("precondition: the focus stays on the button clicked")
    page.keyboard.press("Control+z")
    after = _until_changed(page, spread)
    assert after == aligned, f"one Ctrl+Z gave {after}, expected the aligned fields {aligned} (start {start})"
