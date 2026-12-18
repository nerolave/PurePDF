"""Step 04, the page: replace, cancel, messages, undo and redo (recipe 5, 9, 10, 14, 17)."""

from __future__ import annotations

import re

from playwright.sync_api import expect

from fixtures import e04_pdfs
from test_e04_selection import activate, click_word, open_pdf


def page_text(page):
    return page.evaluate("""async () => {
        const out = [];
        for (const pt of [[120, 97], [80, 97], [160, 97]]) {
            const r = await Editor.api('/api/textedit/locate', {json: {page: 0, points: [pt]}, quiet: true})
                .catch(() => null);
            out.push(r ? r.text : null);
        }
        return out; }""")


def test_enter_replaces_and_marks_modified(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    src = page.locator("#page-image").get_attribute("src")
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    field.fill("Avoir")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(page.locator("#panel-textedit")).to_be_hidden()
    expect(page.locator("#page-image")).not_to_have_attribute("src", src)
    assert page_text(page)[0] == "Avoir"
    assert page.locator(".message.warning").count() == 0  # original font kept, no notice


def test_button_replaces(page, ui):
    data = e04_pdfs.arial_full_pdf()
    open_pdf(page, ui, "a.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    page.get_by_label("Nouveau texte").fill("Avoir")
    page.get_by_role("button", name="Remplacer").click()
    expect(page.locator("#doc-modified")).to_be_visible()
    assert page_text(page)[0] == "Avoir"


def test_escape_and_cancel_change_nothing(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    field.fill("Avoir")
    field.press("Escape")
    expect(page.locator("#panel-textedit")).to_be_hidden()
    click_word(page, data, "Facture")
    page.get_by_label("Nouveau texte").fill("Avoir")
    page.locator("#panel-textedit").get_by_role("button", name="Annuler").click()
    expect(page.locator("#panel-textedit")).to_be_hidden()
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert page_text(page)[0] == "Facture"


def test_replacement_font_is_announced(page, ui):
    data = e04_pdfs.arial_subset_pdf()
    open_pdf(page, ui, "s.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    field.fill("Avoir")
    field.press("Enter")
    expect(page.locator(".message.warning")).to_have_text(
        "Police de remplacement\u00a0: « Arial », de la même famille que la police du document "
        "(« Arial Regular »), "
        "qui n'a pas toutes les lettres du nouveau texte.")


def test_reduced_size_is_announced(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    field.fill("Facturations")
    field.press("Enter")
    warning = page.locator(".message.warning")
    expect(warning).to_have_text(re.compile(r"^Texte réduit de 12 pt à \d+(,\d)? pt pour tenir dans la place disponible\.$"))


def test_too_long_text_is_refused_in_french(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    field.fill("beaucoup trop long pour tenir ici")
    field.press("Enter")
    expect(page.locator(".message.error")).to_have_text(
        "Le nouveau texte ne tient pas dans la place disponible, même à la moitié de la taille "
        "d'origine (12 pt, minimum 6 pt). Raccourcissez-le.")
    expect(page.locator("#doc-modified")).to_be_hidden()


def test_api_codes_show_french_only(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    expect(field).to_have_value("Facture")
    page.evaluate("document.getElementById('textedit-input').value = 'a\\u0007b'")
    field.press("Enter")
    expect(page.locator(".message.error")).to_contain_text("caractère invisible (retour à la ligne")
    texts = page.locator(".message").all_inner_texts()
    assert not any(re.search(r"\b(the|text|word|refused)\b", t) for t in texts), texts


def test_undo_redo_of_a_correction_and_ctrl_z_in_the_field(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    field.fill("Avoir")
    field.press("Enter")
    expect(page.locator("#doc-modified")).to_be_visible()
    # Typing in the field: Ctrl+Z belongs to the field, never to the document.
    click_word(page, data, "mois")
    expect(field).to_have_value("mois")
    field.fill("an")
    field.press("Control+z")
    expect(page.locator("#btn-undo")).to_be_enabled()
    expect(page.locator("#doc-modified")).to_be_visible()
    assert page_text(page)[0] == "Avoir"
    field.press("Escape")
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert page_text(page)[0] == "Facture"
    page.keyboard.press("Control+y")
    expect(page.locator("#doc-modified")).to_be_visible()
    assert page_text(page)[0] == "Avoir"
