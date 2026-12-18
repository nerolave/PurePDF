"""Defect: Ctrl+S while typing in a Formulaire text field saves the file without the value shown.

Recette 03, point 13. A text field of the panel writes its value on the
"change" event, that is on leaving the field. Ctrl+S pressed while the cursor is
still in the field saves at once: the file on disk keeps the old value, while the
panel shows the new one and the page says "Aucune modification à enregistrer."
Expected: after Ctrl+S, the file read back holds the value typed in the field.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs


def _nom_in(path) -> str:
    doc = pymupdf.open(path)
    try:
        return next(w.field_value for w in doc[0].widgets() if w.field_name == "nom") or ""
    finally:
        doc.close()


def test_ctrl_s_in_a_text_field_saves_the_value_typed(page, ui, tmp_path):
    ui.open_bytes(page, "formulaire.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    target = tmp_path / "rempli.pdf"
    # The document gets its own file first, so that Ctrl+S saves without a dialog.
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert _nom_in(target) == ""  # precondition: the field is empty on disk

    panel = page.locator("#panel-form")
    panel.get_by_label("nom").click()
    page.keyboard.type("Jeanne Martin")
    expect(panel.get_by_label("nom")).to_have_value("Jeanne Martin")
    # since step 11 a repeated message (« Document enregistré » again) replaces its line by a
    # new one: the lines present are marked, the answer to Ctrl+S is a line not marked
    page.evaluate("document.querySelectorAll('#messages .message').forEach(m => m.dataset.seen = '1')")
    page.keyboard.press("Control+s")
    page.wait_for_function("document.querySelectorAll('#messages .message:not([data-seen])').length > 0")
    page.wait_for_timeout(500)
    assert _nom_in(target) == "Jeanne Martin", page.locator("#messages .message").last.inner_text()
