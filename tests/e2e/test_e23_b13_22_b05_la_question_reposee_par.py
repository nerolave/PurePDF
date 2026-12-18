"""Step 23, B13 (B05 of step 22): the question asked again by « Nouvelle page vierge » repeats the first.

Defect: a changed PDF open, « Nouvelle page vierge » asks « Le document courant a des modifications
non enregistrées... »; while the question is on the screen, a change reaches the server (a call
that left before, here a rotation sent apart). Once OK is given, the server refuses the agreement
(it was given on another state) and the page asks again, with the very same words: the human who
has just said OK believes a click was lost, and nothing tells that the document changed.

Expected (decision of the human, 2026-11-18, option 1): the second question has words of its own,
on the model of « Images vers PDF » (« Le document ouvert a changé pendant... »).
"""

from __future__ import annotations

import json
import urllib.request

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
from fixtures import e01_pdfs

FIRST = "Le document courant a des modifications non enregistrées."


def rotate_apart(server):
    """A rotation of page 2 sent to the server outside the page (a call that left before)."""
    request = urllib.request.Request(
        server.url + "/api/pages/rotate", method="POST",
        data=json.dumps({"pages": [1], "delta": 90}).encode(),
        headers={"Content-Type": "application/json", "X-Editor-Token": server.token})
    with urllib.request.urlopen(request, timeout=10) as reply:
        return json.loads(reply.read())


def test_the_question_asked_again_says_the_document_changed(page, server, ui):
    asked = []

    def answer(dialog):
        asked.append(dialog.message)
        if len(asked) == 1:
            rotate_apart(server)  # the change arrives while the first question is on the screen
        dialog.accept()

    page.on("dialog", answer)
    ui.open_bytes(page, "trois.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois.pdf", 3)
    T._add(page, ui, "Modification", 0.2, 0.2)
    if not page.evaluate("Editor.state.doc.modified") or asked:
        raise RuntimeError(f"precondition: changed PDF, no question yet ({asked})")
    page.locator("#btn-new").click()
    expect(page.locator("#doc-name")).to_have_text("Sans titre.pdf")
    if len(asked) != 2 or not asked[0].startswith(FIRST):
        raise RuntimeError(f"precondition: the change during the question was not asked about again: {asked}")
    assert asked[1] != asked[0], asked
    assert "a changé" in asked[1], asked[1]
    assert "page vierge" in asked[1], asked[1]
