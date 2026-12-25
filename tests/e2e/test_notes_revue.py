"""Step 99-notes, the review of the code of 2026-12-25: what it read in the scripts, played in the page."""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e88_annoter import SECRET, pane
from test_e89_annotations import ITEMS, wait_items
from test_e89_barre_presentation import in_the_window
from test_notes_blocs import card, shown, until
from fixtures.e88_pdfs import lesson_pdf


def test_the_lock_of_the_private_notes_empties_their_block(page, ui):
    in_the_window(page)
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    page.evaluate("""async (s) => { await Editor.api('/api/annoter/comment', {json: {text: 'texte tenu secret', password: s,
      point: {page: 0, x: 380, y: 60}, revision: Editor.state.doc.revision}}); await Editor.refresh(); }""", SECRET)
    wait_items(page, 1)
    shown(page, "fenetre")
    block = page.locator(".marge-card")
    block.click()
    field = page.get_by_role("dialog").locator("input[type=password]").first
    field.fill(SECRET)
    field.press("Enter")
    expect(block).to_contain_text("texte tenu secret")
    ui.open_task(page, "Annoter")
    pane(page).get_by_role("button", name="Verrouiller les notes privées").click()
    expect(block).to_contain_text("cliquez pour la lire")
    assert "texte tenu secret" not in page.content()


def test_an_author_made_of_spaces_hides_no_block(page, ui):
    doc = pymupdf.open()
    sheet = doc.new_page()
    for title, text, y in ((" ", "Sans nom", 100), ("Camille", "Avec un nom", 300)):
        sheet.add_text_annot((300, y), text).set_info(title=title)
    in_the_window(page)
    ui.open_bytes(page, "autre.pdf", doc.tobytes())
    ui.wait_open(page, "autre.pdf", 1)
    wait_items(page, 2)
    assert " " in [it["author"] for it in page.evaluate(ITEMS)], "precondition: the engine gives the name as it is"
    shown(page, "fenetre")
    for text in ("Sans nom", "Avec un nom"):
        expect(card(page, text)).to_be_visible()
    assert card(page, "Sans nom").bounding_box()["y"] != card(page, "Avec un nom").bounding_box()["y"]


def test_the_zoom_taken_for_the_blocks_is_given_back_to_the_next_document(page, ui):
    with pymupdf.open() as doc:
        plain = (doc.new_page(), doc.tobytes())[1]
        doc[0].add_text_annot((300, 100), "Une note").set_info(title="Camille")
        noted = doc.tobytes()
    in_the_window(page)
    page.set_viewport_size({"width": 1100, "height": 800})
    ui.open_bytes(page, "note.pdf", noted)
    ui.wait_open(page, "note.pdf", 1)
    wait_items(page, 1)
    page.evaluate("Editor.setZoom(1.1)")
    shown(page, "fenetre")
    until(page, lambda: page.evaluate("Editor.state.zoom") < 1.09, "precondition: the page gave way to the blocks")
    ui.open_bytes(page, "simple.pdf", plain)
    ui.wait_open(page, "simple.pdf", 1)
    until(page, lambda: abs(page.evaluate("Editor.state.zoom") - 1.1) < 1e-6, "the zoom stays the one of the blocks")
