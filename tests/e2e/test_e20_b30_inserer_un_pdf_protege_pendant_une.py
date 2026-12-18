"""Step 20, validator (targeted pass, round 2): inserting a protected PDF while « Corriger le texte »
holds a typed text asks the question of the input twice.

Defect: « Corriger le texte » armed, the word « Dossier » chosen, « Nouveau » typed. « Insérer un PDF
après cette page » of the menu « … » of a thumbnail, a protected PDF picked: the question
« Abandonner le texte en cours de modification ? » is asked (accepted), the engine asks the
password of the source, and once it is given the question of the input is asked a second time
for the same gesture (Editor.api asks every call: mayChangeDocument, with keep, does not end the
view of the word, so its retry with the password is asked again).

Expected (B24, B25 of step 20: « Valider » or « Abandonner » then the operation is done once, no
double question): one question for the gesture; the source inserted after it.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from test_e10_saisie import QUESTION, _chosen_word


class Precondition(Exception):
    pass


def test_a_protected_insertion_asks_the_input_once(page, ui):
    questions = []
    _chosen_word(page, ui, questions, accept=True)  # preconditions read inside
    pages_before = page.evaluate("Editor.state.doc.page_count")
    page.locator('.thumb[data-page="0"]').hover()
    page.locator('.thumb[data-page="0"] button[aria-label^="Actions"]').click()
    with page.expect_file_chooser() as chooser:
        page.locator("[role=menu] [role=menuitem]").filter(has_text="Insérer un PDF").first.click()
    chooser.value.set_files(files=[{"name": "secret.pdf", "buffer": f.encrypted_source_pdf(),
                                    "mimeType": "application/pdf"}])
    dialog = page.get_by_role("dialog", name="PDF protégé")
    expect(dialog).to_be_visible()
    if questions != [QUESTION]:
        raise Precondition(f"the first call should have asked once, got {questions}")
    page.get_by_label("Mot de passe du PDF").fill(f.PASSWORD)
    page.get_by_role("button", name="Valider le mot de passe").click()
    f.wait_message(page, "success", "insérée")
    assert page.evaluate("Editor.state.doc.page_count") == pages_before + 2
    assert questions == [QUESTION], f"questions asked for one insertion: {questions}"


def _insert_protected(page):
    page.locator('.thumb[data-page="0"]').hover()
    page.locator('.thumb[data-page="0"] button[aria-label^="Actions"]').click()
    with page.expect_file_chooser() as chooser:
        page.locator("[role=menu] [role=menuitem]").filter(has_text="Insérer un PDF").first.click()
    chooser.value.set_files(files=[{"name": "secret.pdf", "buffer": f.encrypted_source_pdf(),
                                    "mimeType": "application/pdf"}])
    dialog = page.get_by_role("dialog", name="PDF protégé")
    expect(dialog).to_be_visible()
    return dialog


def test_a_wrong_then_right_password_asks_the_input_once(page, ui):
    """Same gesture, a wrong password first: the retries of the gesture do not ask again."""
    questions = []
    _chosen_word(page, ui, questions, accept=True)
    pages_before = page.evaluate("Editor.state.doc.page_count")
    dialog = _insert_protected(page)
    page.get_by_label("Mot de passe du PDF").fill("not-the-password")
    page.get_by_role("button", name="Valider le mot de passe").click()
    expect(dialog.get_by_text("Mot de passe incorrect")).to_be_visible()
    page.get_by_label("Mot de passe du PDF").fill(f.PASSWORD)
    page.get_by_role("button", name="Valider le mot de passe").click()
    f.wait_message(page, "success", "insérée")
    assert page.evaluate("Editor.state.doc.page_count") == pages_before + 2
    assert questions == [QUESTION], f"questions asked for one insertion: {questions}"


def test_images_to_pdf_asks_before_dropping_the_input(page, ui):
    """« Images vers PDF » replaces the document: a typed text of « Corriger le texte » is asked
    first; refused, the document, the word and the typed text stay."""
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)
    typed = field.input_value()
    with page.expect_file_chooser() as chooser:
        page.evaluate("document.getElementById('tool-images-to-pdf').click()")
    chooser.value.set_files(files=[{"name": "photo.png", "buffer": f.png_image(), "mimeType": "image/png"}])
    for _ in range(50):
        if questions or page.evaluate("Editor.state.doc.name") != "atelier.pdf":
            break
        page.wait_for_timeout(100)
    assert questions == [QUESTION], f"questions asked: {questions}"
    page.wait_for_timeout(300)
    assert page.evaluate("Editor.state.doc.name") == "atelier.pdf"
    expect(field).to_have_value(typed)
