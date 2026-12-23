"""Step 57, point 5 (defect B12 of step 48): Ctrl+Z with a block of « Signer et dater » still
pending removed the block AND undid the operation validated before it.

Defect: the pending block of a signature (overlay.js) is no step of any history: Ctrl+Z went to
the history of the document, which undid the text validated before, and the new revision closed
the block (« Opération annulée : ajout de texte »). Same with an ordinary signature drawn.

Expected: Ctrl+Z, or « Annuler » of the top bar, with a block of a signature or an image pending
removes that block only; the operation validated before stays, and a second Ctrl+Z undoes it.
"""

from __future__ import annotations

import base64

import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

FORMAT = '#side [role=toolbar][aria-label="Mise en forme du texte"]'
BLOCK = ".e03-image"


def _text_validated(page, ui):
    ui.open_bytes(page, "bloc.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "bloc.pdf", 3)
    ui.command(page, "Texte").click()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.2)
    page.get_by_label("Texte à ajouter").fill("Texte d'avant")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout de texte"


def _sign_and_date(page, ui):
    ui.keep_date(page)
    ui.open_task(page, "Ajouter")
    page.locator("#side").get_by_role("button", name="Signer et dater", exact=True).click()


def _drawn(page, ui):
    dialog = ui.signature_tab(page, "Dessiner")
    canvas = dialog.get_by_label("Cadre de dessin").bounding_box()
    page.mouse.move(canvas["x"] + canvas["width"] * 0.1, canvas["y"] + canvas["height"] * 0.5)
    page.mouse.down()
    page.mouse.move(canvas["x"] + canvas["width"] * 0.9, canvas["y"] + canvas["height"] * 0.4, steps=6)
    page.mouse.up()
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)


@pytest.mark.parametrize("pending", [_sign_and_date, _drawn], ids=["signer_et_dater", "signature_dessinee"])
@pytest.mark.parametrize("how", ["ctrl_z", "bouton_annuler"])
def test_undo_with_a_pending_block_removes_the_block_only(page, ui, pending, how):
    png = "data:image/png;base64," + base64.b64encode(e03_pdfs.png_alpha()).decode("ascii")
    page.evaluate("(png) => Editor.api('/api/signature-gardee', {json: {kind: 'draw', width: 120,"
                  " height: 60, png}})", png)
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    _text_validated(page, ui)
    revision = page.evaluate("Editor.state.doc.revision")
    pending(page, ui)
    # « Signer et dater »: two blocks since step 96, one gesture taken back at once
    expect(page.locator(BLOCK)).to_have_count(2 if pending is _sign_and_date else 1)

    if how == "ctrl_z":
        page.evaluate("document.activeElement && document.activeElement.blur()")   # the key goes to the page
        page.keyboard.press("Control+z")
    else:
        page.locator("#btn-undo").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message").last).to_contain_text("rien n'a été annulé")
    assert page.evaluate("Editor.state.doc.revision") == revision
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout de texte"

    page.keyboard.press("Control+z")   # the next one undoes the text validated
    expect(page.locator(".message").last).to_contain_text("Opération annulée")
    assert page.evaluate("Editor.state.doc.can_undo") is False
