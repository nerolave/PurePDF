"""Step 72, defect: the guard of the pinch refused, with no message, a save, an undo or a redo.

Review of round 2: to close B01 the finger bridge (main.js) refused every call that changes the
document from the second finger until 400 ms after the last lift (``Editor.watchCalls``, refused as
``input_kept``, which says nothing). Ctrl+Z, Ctrl+Y, Ctrl+S given at the keyboard in that time did
nothing, and nothing said so.

Expected (recipe .claude/conv/editeur-pdf/recettes/72.md, point 3: the pinch only zooms): Ctrl+Z
pressed right after a pinch undoes, the document reads the change. The fingers are Chromium's, as
in ``test_e72_pincer``.
"""

from __future__ import annotations

import time

import pymupdf
from playwright.sync_api import expect

from test_e71_glisser_au_doigt import finger_page, open_doc  # noqa: F401
from test_e72_pincer import pinch, touches, viewer_centre, zoom

FIELDS_JS = "Editor.api('/api/formprep/fields').then((d) => d.fields.length)"


def _pdf() -> bytes:
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 100), f"Feuille {i + 1}", fontsize=20)
    return doc.tobytes()


def field_created(page, ui) -> None:
    """Under « Préparer », a field « Texte1 » created by a click of the mouse: one change to undo."""
    open_doc(page, ui, _pdf(), "form.pdf", 3)
    ui.open_task(page, "Formulaire")
    page.locator('[role=group][aria-label="Partie du formulaire"]').get_by_role(
        "button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Types de champ").get_by_role("button", name="Texte").click()
    img = page.locator("#page-image").bounding_box()
    page.mouse.click(img["x"] + img["width"] * 0.3, img["y"] + img["height"] * 0.3)
    expect(page.locator("#formprep-layer .e29-field")).to_have_count(1)
    page.wait_for_function("Editor.state.doc.undo_label === 'Créer le champ Texte1'")
    assert page.evaluate(FIELDS_JS) == 1


def wait_no_field(page, timeout: float = 5.0) -> int:
    """The number of fields the document reads, polled until none or ``timeout`` seconds."""
    deadline = time.monotonic() + timeout
    n = page.evaluate(FIELDS_JS)
    while n and time.monotonic() < deadline:
        page.wait_for_timeout(100)
        n = page.evaluate(FIELDS_JS)
    return n


def test_ctrl_z_right_after_a_pinch_undoes(finger_page, ui):
    page = finger_page
    field_created(page, ui)
    zoom0 = zoom(page)
    c = viewer_centre(page)
    pinch(page, (c[0], c[1] + 150), 100, 200, lift=False)
    touches(page, "touchEnd", [])
    page.keyboard.press("Control+z")   # within the 400 ms the guard of round 2 held after the lift
    assert zoom(page) > zoom0 * 1.3, (zoom0, zoom(page))
    left = wait_no_field(page)
    assert left == 0, f"Ctrl+Z after the pinch did nothing: {left} field(s), " \
                      f"history {page.evaluate('Editor.state.doc.undo_label')!r}"
