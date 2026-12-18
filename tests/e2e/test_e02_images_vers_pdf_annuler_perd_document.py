"""Defect (closing ergonomics pass, step 02, turn 3): one Ctrl+Z too many drops the
protection of the document made by "Images vers PDF" (regression of B02 by undo).

The fix of B02 marks the converted document modified through an empty undoable step
"Images vers PDF". Undoing that step (Ctrl+Z or "Annuler", for instance once too many
after a rotation) changes nothing visible but puts the document back to "not
modified": the "modifié" mark disappears, and "Ouvrir" another PDF then replaces the
converted document at once, without the confirmation asked for unsaved changes. The
pages built from the images, never written to a file, are lost without a word.

Expected: a document that was never written to a file stays protected whatever the
undo history says; "Ouvrir" asks before dropping it, and refused, it stays open.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f


def test_undo_does_not_drop_the_protection_of_the_converted_document(page, ui):
    ui.open_task(page, "Convertir")
    f.pick(page, "Images vers PDF", [("photo.png", f.png_image(), "image/png"),
                                     ("scan.jpg", f.jpeg_image(), "image/jpeg")])
    f.wait_message(page, "success", "Nouveau document de 2 pages")
    ui.command(page, "Tourner à droite").click()
    f.wait_message(page, "success", "Rotation à droite de 1 page")
    # Undo the rotation, then once more (one Ctrl+Z too many).
    page.keyboard.press("Control+z")
    expect(page.locator("#btn-undo")).to_be_enabled()
    page.keyboard.press("Control+z")
    expect(page.locator("#btn-undo")).to_be_disabled()
    # Precondition, read apart: still the converted document, its two pages, never written.
    state = f.doc_state(page)
    assert (state["name"], state["page_count"], state["path"]) == ("photo.pdf", 2, None), state

    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    f.pick(page, "Ouvrir", [("autre.pdf", f.other_pdf(), "application/pdf")])
    # either issue ends the wait: a question asked, or the other document opened
    for _ in range(50):
        if asked or page.evaluate("Editor.state.doc.name") != "photo.pdf":
            break
        page.wait_for_timeout(100)
    assert asked, ("after undoing its steps, the converted document (never saved) was replaced "
                   "by Ouvrir without any confirmation; its pages are lost")
    expect(page.locator("#doc-name")).to_have_text("photo.pdf")
