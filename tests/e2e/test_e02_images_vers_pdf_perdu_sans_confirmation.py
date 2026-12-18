"""Defect (ergonomics pass, step 02, turn 1): the document made by "Images vers PDF" is
dropped without confirmation.

"Images vers PDF" opens a new document that has never been saved (point 6), but it is
not marked modified: no "modifié" mark, and "Ouvrir" another PDF replaces it at once,
without the confirmation that "Ouvrir" asks before dropping unsaved changes. The pages
built from the images are lost without a word.

Expected: before replacing a document that was never saved, the page asks, as for a
document with unsaved changes; refused, the converted document stays open.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f


def test_open_asks_before_dropping_the_converted_document(page, ui):
    ui.open_task(page, "Convertir")
    f.pick(page, "Images vers PDF", [("photo.png", f.png_image(), "image/png")])
    f.wait_message(page, "success", "Nouveau document de 1 page créé à partir des images")
    # precondition: the open document is the converted one, never written to a file
    state = f.doc_state(page)
    assert state["name"] == "photo.pdf" and state["path"] is None
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    f.pick(page, "Ouvrir", [("autre.pdf", f.other_pdf(), "application/pdf")])
    # either issue ends the wait: a question asked, or the other document opened
    for _ in range(50):
        if asked or page.evaluate("Editor.state.doc.name") != "photo.pdf":
            break
        page.wait_for_timeout(100)
    assert asked, "the converted document was replaced without any confirmation"
    expect(page.locator("#doc-name")).to_have_text("photo.pdf")
