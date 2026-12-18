"""Step 25, B09 (01/B26): Ctrl+Z with nothing to undo shows the red error « Rien à annuler. ».

Defect: stepHistory of core.js called the server without reading can_undo (or can_redo): on an
open document not modified, Ctrl+Z (or Ctrl+Y) got nothing_to_undo and showed it as an error,
while the button « Annuler » is disabled and does nothing.

Expected: with nothing to undo or redo, the shortcut does nothing, as the disabled button: no
message, no call to the server. When the history emptied between the state read and the call,
no red message either.
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from fixtures import e01_pdfs


def _open(page, ui):
    ui.open_bytes(page, "simple.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "simple.pdf", 1)
    if page.evaluate("Editor.state.doc.can_undo || Editor.state.doc.can_redo"):
        raise RuntimeError("the document opened has a history")
    page.locator("#viewer").click(position={"x": 5, "y": 5})


def test_ctrl_z_and_ctrl_y_with_nothing_to_undo_say_nothing(page, ui):
    _open(page, ui)
    calls = []
    page.on("request", lambda r: calls.append(r.url) if "/api/document/undo" in r.url
            or "/api/document/redo" in r.url else None)
    before = page.locator("#messages .message").count()
    for key in ("Control+z", "Control+y", "Control+Shift+z"):
        page.keyboard.press(key)
    page.wait_for_timeout(500)
    expect(page.locator("#messages .message.error")).to_have_count(0)
    assert page.locator("#messages .message").count() == before
    assert calls == [], calls


def test_a_history_emptied_meanwhile_says_nothing_in_red(page, ui):
    _open(page, ui)
    page.route("**/api/document/undo", lambda route: route.fulfill(
        status=409, content_type="application/json",
        body=json.dumps({"error": "nothing_to_undo", "detail": "Nothing to undo."})))
    # the state read says there is a step to undo, the server has none any more
    page.evaluate("Editor.state.doc.can_undo = true")
    page.keyboard.press("Control+z")
    page.wait_for_timeout(500)
    expect(page.locator("#messages .message.error")).to_have_count(0)
    # the state is read again from the server: nothing to undo
    page.wait_for_function("Editor.state.doc && Editor.state.doc.can_undo === false")
    expect(page.locator("#btn-undo")).to_be_disabled()
