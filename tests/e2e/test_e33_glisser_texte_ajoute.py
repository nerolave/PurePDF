"""Step 33, defect of the ergonomics pass (recette, points 4 and 6): a text added by « Texte »
(click on the page, typing, « Valider ») cannot be selected by the mouse under « Sélectionner »:
a drag over its words selects nothing and moves the text instead (message « Texte déplacé. »,
the document changes revision and is marked modified).

Distinct from B03 (a test that laid the text by the route): here every step is a gesture.

Expected: point 4, « Glisser la souris sélectionne les mots sous elle », and point 6, the text
added by « Texte » is copied like the rest; the drag of the tool leaves the document as it is
(« Le PDF n'est jamais modifié par l'outil ») and selects the words dragged over.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs
from fixtures import e33_pdfs as F

AREA = "Texte à ajouter"
FORMAT = '#side [role=toolbar][aria-label="Mise en forme du texte"]'


def test_a_drag_over_a_text_of_texte_selects_it_and_moves_nothing(page, server, ui):
    F.grant_clipboard(page, server)
    ui.open_bytes(page, "e19.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "e19.pdf", 3)
    ui.command(page, "Texte").click()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.3)
    page.get_by_label(AREA).fill("Bonjour monde")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.get_by_label(AREA)).to_have_count(0)
    page.keyboard.press("Escape")
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")
    F.wait_layer(page, 0)
    first = F.words(page).filter(has_text="Bonjour").first
    last = F.words(page).filter(has_text="monde").first
    expect(first).to_be_visible()
    rev = page.evaluate("Editor.state.doc.revision")
    F.clear_clipboard(page)
    F.drag_select(page, first, last)
    page.wait_for_timeout(500)  # a move, if one is sent, has its reply by then
    moved = page.evaluate("r => Editor.state.doc.revision !== r", rev)
    selected = page.evaluate("String(window.getSelection())")
    assert not moved and "Bonjour" in selected and "monde" in selected, (
        f"drag over the text of « Texte »: revision changed={moved}, selection={selected!r}")
