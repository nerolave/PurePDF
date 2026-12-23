"""Review of the page, finding 5: metadata typed in « Structure » and not applied yet were erased
by a change of task or by closing the panel.

What the tests showed: a change of task and the panel closed, at the same revision, only hide
the inputs (``sync`` of app/static/structure.js returns before it empties anything): what was
typed is still there, and the first two tests pin it (green before the fix too). The loss is
the one of a new revision (any operation, an undo, a save): the panel is read again and the
inputs hold the values of the document, without a word.

Expected: what was typed is there again when the panel comes back, as long as the document is
the same and did not change meanwhile, and « Appliquer les métadonnées » writes it. When the
document changed meanwhile, the typed text is not carried over and the user is told, as the panel
« Formulaire » does for a pending text.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e06_pdfs
from volet_droit import toggle_panel

CHANGED = "Le document a changé entre-temps\u00a0: saisissez de nouveau les métadonnées."


def panel(page):
    return page.locator("#panel-structure")


def open_full(page, ui) -> None:
    data = e06_pdfs.CASES["full"]()
    ui.open_bytes(page, "full.pdf", data)
    ui.wait_open(page, "full.pdf", pymupdf.open("pdf", data).page_count)
    ui.open_task(page, "Structure")
    expect(panel(page).get_by_role("heading", name="Objets")).to_be_visible()


def type_two_fields(page) -> None:
    page.locator("#structure-title").fill("Rapport corrigé")
    page.locator("#structure-author").fill("Zoé Lefèvre")


def expect_typed(page) -> None:
    expect(page.locator("#structure-title")).to_have_value("Rapport corrigé")
    expect(page.locator("#structure-author")).to_have_value("Zoé Lefèvre")
    # a field not touched still shows the value of the document
    expect(page.locator("#structure-subject")).to_have_value("Bilan de l'exercice")


def test_typed_metadata_survive_a_change_of_task(page, ui):
    open_full(page, ui)
    type_two_fields(page)
    ui.open_task(page, "Pages")
    expect(page.locator("#structure-title")).to_be_hidden()
    ui.open_task(page, "Structure")
    expect_typed(page)
    expect(page.get_by_text(CHANGED)).to_have_count(0)
    # what came back is what is written
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message.success").last).to_have_text("Métadonnées appliquées.")
    with document.locked() as doc:
        assert doc.metadata["title"] == "Rapport corrigé"
        assert doc.metadata["author"] == "Zoé Lefèvre"
        assert doc.metadata["subject"] == "Bilan de l'exercice"
    # applied: nothing typed is left, so nothing is said about it
    expect(page.locator("#structure-title")).to_have_value("Rapport corrigé")
    expect(page.get_by_text(CHANGED)).to_have_count(0)


def test_typed_metadata_survive_the_panel_closed_and_opened(page, ui):
    open_full(page, ui)
    type_two_fields(page)
    toggle_panel(page)
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ferme")
    toggle_panel(page)
    expect(page.locator("#app-frame")).not_to_have_attribute("data-volet", "ferme")
    expect_typed(page)


def test_typed_metadata_are_dropped_with_a_word_when_the_document_changed(page, ui):
    open_full(page, ui)
    type_two_fields(page)
    ui.click_command(page, "Tourner à gauche")
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(page.locator(".message.error").last).to_have_text(CHANGED)
    ui.open_task(page, "Structure")
    expect(page.locator("#structure-title")).to_have_value("Rapport annuel")
    expect(page.locator("#structure-author")).to_have_value("Claire Martin")
    expect(page.locator("#messages").get_by_text(CHANGED)).to_have_count(1)
