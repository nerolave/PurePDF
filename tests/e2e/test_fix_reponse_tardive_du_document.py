"""Fix of 2026-11-29 (review of the page, finding 12, part of core.js): a late reply of
GET /api/document overwrote a newer state of the document.

Defect: setDoc took every description it was given. A refresh whose reply came after the reply of
a later operation put the page back on the older description: wrong « modifié », wrong undo
button, images asked at a revision gone.

The late reply is made by the test (declared substitution): the first GET /api/document is read
from the real server at once, and its reply is handed to the page only after a rotation and its
own refresh are over. The revision of the engine never goes down nor repeats in a process
(app/engine/document.py), so a description of a smaller revision is always an older one.

Expected: the older description is dropped; the page keeps the newest revision and its state.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect


def _two_pages() -> bytes:
    doc = pymupdf.open()
    for n in range(2):
        doc.new_page(width=595, height=842).insert_text((60, 90), f"Page {n + 1}", fontsize=22)
    data = doc.tobytes()
    doc.close()
    return data


def test_a_late_description_never_replaces_a_newer_one(page, ui):
    ui.open_bytes(page, "deux.pdf", _two_pages())
    ui.wait_open(page, "deux.pdf", 2)
    old = page.evaluate("Editor.state.doc.revision")
    rotation = page.evaluate("Editor.state.doc.pages[0].rotation")
    held = []

    def hold_the_first(route):
        if held or route.request.method != "GET":
            route.continue_()
            return
        held.append((route, route.fetch()))

    page.route("**/api/document", hold_the_first)
    # void: the evaluation must not wait for the promise of the held refresh
    page.evaluate("void (window.__late = Editor.refresh().then(() => 'done'))")
    page.wait_for_timeout(300)
    assert len(held) == 1, "precondition: the refresh is held"

    ui.click_command(page, "Tourner à droite")
    page.wait_for_function("r => Editor.state.doc.revision > r", arg=old)
    page.wait_for_function("r => Editor.state.doc.pages[0].rotation !== r", arg=rotation)
    expect(page.locator("#btn-undo")).to_be_enabled()
    newest = page.evaluate("Editor.state.doc.revision")

    route, response = held[0]
    assert response.json()["revision"] == old, "precondition: the held reply is the older description"
    route.fulfill(response=response)
    assert page.evaluate("window.__late") == "done"
    page.wait_for_timeout(300)

    assert page.evaluate("Editor.state.doc.revision") == newest
    assert page.evaluate("Editor.state.doc.pages[0].rotation") != rotation
    expect(page.locator("#btn-undo")).to_be_enabled()
    expect(page.locator("#doc-modified")).to_be_visible()
