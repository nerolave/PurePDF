"""Step 25, B26 (04/B05): a double Entrée on « Remplacer » of « Corriger le texte ».

Two presses of Entrée sent before the first answer made two calls: the first one wrote
the correction, the second one was refused by the revision (no double), but its red
message « Le document a changé depuis le choix du mot : cliquez de nouveau » came next
to « Texte remplacé. ».

Expected: a second sending is ignored while the first one runs: one call, one
correction, the message of success and no error.
"""

from __future__ import annotations

from playwright.sync_api import expect

from app.engine import document
from fixtures import e04_pdfs, e25_p2_pdfs
from test_e04_selection import activate, click_word, open_pdf


def test_second_enter_while_the_first_runs_is_ignored(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    expect(field).to_have_value("Facture")
    field.fill("Avoir")
    e25_p2_pdfs.watch_fetch(page, ["/api/textedit/replace"])
    e25_p2_pdfs.double_enter(page, "textedit-input")
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    e25_p2_pdfs.settle(page)
    errors = page.locator(".message.error").all_inner_texts()
    assert errors == [], f"error messages after a double Entrée: {errors!r}"
    assert e25_p2_pdfs.calls(page, "/api/textedit/replace") == 1
    with document.locked() as doc:
        text = doc[0].get_text()
    assert text.count("Avoir") == 1 and "Facture" not in text
