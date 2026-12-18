"""Step 37, recipe point 7 (validator, ergonomics pass t1): geste 20 of the test sheet.

Defect: ``docs/essai_mac.md`` (« Fiche d'essai.txt » of the Mac kit), geste 20, says that on
closing the window with a change « l'éditeur demande s'il faut abandonner les changements ;
après « oui », la fenêtre se ferme ». The question the editor asks (``#close-dialog``, the one
``app/window.py`` hands the closing to) is « … Les enregistrer avant de fermer ? » with the
buttons « Enregistrer », « Ne pas enregistrer » and « Annuler »: there is no « oui » to click,
and answering the question the sheet describes (abandon? yes) with the first button would save.

Expected: every button the geste names between « » after « À voir » is a button of the
question the editor really asks on the Mac page.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_pdfs as f8

SHEET = Path(__file__).resolve().parents[2] / "docs" / "essai_mac.md"
MAC = "Object.defineProperty(Navigator.prototype, 'platform', { get: () => 'MacIntel' });"


def _geste(number: int) -> str:
    blocks = re.split(r"\n\s*\n", SHEET.read_text(encoding="utf-8"))
    found = [b for b in blocks if re.match(rf"\s*\[ \] {number}\.", b)]
    assert len(found) == 1, found
    return found[0]


@pytest.fixture
def mac_page(browser, server):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    context.add_init_script(MAC)
    page = context.new_page()
    page.set_default_timeout(10000)
    page.goto(server.page_url)
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    yield page
    context.close()


def test_the_answer_the_sheet_names_on_closing_is_a_button_of_the_question(mac_page, ui):
    geste = _geste(20)
    assert "fermez la fenêtre" in geste, geste
    named = re.findall(r"«\s*([^»]+?)\s*»", geste.split("À voir", 1)[1])
    assert named, geste

    p = mac_page
    f2.open_doc(p, f8.named_pages_pdf(2), "logiciel.pdf")
    expect(p.locator("#page-image")).to_be_visible()
    ui.click_command(p, "Tourner à droite")
    expect(p.locator("#doc-modified")).to_be_visible()
    # the closing of the window: app/window.py cancels it and calls Editor.askClose(modified)
    # (not awaited: its promise settles once the question is answered)
    p.evaluate("() => { Editor.askClose(true); }")
    dialog = p.locator("#close-dialog")
    expect(dialog).to_be_visible()
    buttons = [b.strip() for b in dialog.locator("button").all_inner_texts()]
    missing = [n for n in named if n not in buttons]
    assert not missing, (f"geste 20 names {named}, the question of the editor has the buttons {buttons}: "
                         f"{missing} cannot be clicked")
