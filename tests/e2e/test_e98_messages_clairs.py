"""Step 98: messages that say what the user needs: the file refused is named (01/B30), a document
modified is not said to close by itself (31/B11), the question of « Tout appliquer » says that a
field loses its value everywhere (25/B102); a pill keeps nothing of the one before (24/B08)."""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import expect

import test_e24_pinceau_page as e24
from fixtures import e25_p2_pdfs
from test_e06_panneau_structure import answer_dialogs, panel, wait_loaded

NB = "\u00a0"


@pytest.mark.parametrize("folder", ["C:/Dossier/", "\\\\nas\\partage\\"])
def test_the_file_that_cannot_be_read_is_named(page, folder):
    page.route("**/api/document/open-path", lambda r: r.fulfill(
        status=409, content_type="application/json",
        body=json.dumps({"error": "file_unreadable", "code": "file_unreadable", "message": "cannot read"})))
    page.evaluate("(path) => { Editor._openPath(path); }", folder + "Devis été.pdf")
    expect(page.locator(".message.error")).to_have_count(1)
    expect(page.locator(".message.error")).to_have_text(
        f"Le fichier « Devis été.pdf » ne peut pas être lu{NB}: il est peut-être ouvert dans un autre "
        "programme, ou l'accès est refusé.")


@pytest.mark.parametrize("modified", [False, True])
def test_a_slow_closing_promises_only_what_follows(page, ui, modified):
    e24.open_doc(page, ui)
    if modified:
        page.evaluate("Editor.api('/api/pages/rotate', { json: { pages: [0], angle: 90 } }).then(() => Editor.refresh())")
        page.wait_for_function("Editor.state.doc.modified")
    held = []
    page.route("**/api/document/close", lambda r: held.append(r))
    page.locator("#btn-close").click()
    expect(page.locator(".message.info").last).to_have_text(
        f"Le document termine une opération{NB}: "
        + ("la question sur ses modifications s'affichera ensuite." if modified else "il se fermera ensuite."))
    for route in held:
        route.abort()


def test_the_question_says_that_a_field_loses_its_value_everywhere(page, ui):
    ui.open_bytes(page, "notes.pdf", e25_p2_pdfs.note_with_far_reply_pdf())
    ui.wait_open(page, "notes.pdf", 1)
    wait_loaded(page, ui=ui)
    seen = answer_dialogs(page, accept=False)
    panel(page).get_by_role("button", name="Tout appliquer", exact=True).click()
    page.wait_for_timeout(200)
    assert len(seen) == 1 and "Un champ touché perd sa valeur partout où il s'affiche." in seen[0], seen


def test_the_pill_of_the_next_tool_keeps_nothing_of_the_waiting_painter(page, ui):
    e24.open_doc(page, ui)
    e24.tool(page, ui, "Modifier le paragraphe")
    e24.open_block(page, 0, "Une phrase")
    e24._load_kept_then_cancel(page)
    assert "e24-waiting" in page.locator("#tool-pill").get_attribute("class").split()
    e24.tool(page, ui, "Corriger le texte")
    assert "e24-waiting" not in page.locator("#tool-pill").get_attribute("class").split()
