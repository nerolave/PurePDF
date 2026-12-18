"""The back button « Corriger » of the panel « Mise en forme » drops a modified text without a question.

Recette 09, points 4 and 9 (the formatting of an edited block lives in the panel, with a
back button to the task; the behaviour of step 07 is unchanged). Step 07 never drops a
modified zone without the question « Abandonner le texte en cours de modification ? »:
only Valider, Annuler and Échap close it at once, every other gesture asks first, and a
click on a task of the rail or on « Quitter » of the pill does ask. The back button
« Corriger » at the top of the panel (accessible name « Retour à Corriger »), new in step
09, closes the zone at once: the text typed is lost, no question, nothing written.

Expected: after a click on the back button with a modified text, either the question was
asked (refused here, the zone stays), or the zone is still open with its text, or the text
was written to the document.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e09_captures_aide as aide


def test_back_button_never_drops_a_modified_paragraph_without_a_question(page, ui):
    questions = []

    def refuse(dialog):
        questions.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", refuse)
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.click_command(page, "Modifier le paragraphe")
    expect(page.locator("#tool-pill")).to_be_visible()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 200 / 595, box["y"] + box["height"] * 150 / 842)
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    zone.click()
    page.keyboard.press("End")
    page.keyboard.type(" AJOUT")
    expect(zone).to_contain_text("AJOUT")  # the decor: a zone whose text is modified
    back = page.locator("#panel-slot").get_by_role("button", name="Retour à Corriger", exact=True)
    expect(back).to_be_visible()

    back.click()
    page.wait_for_timeout(600)

    kept = page.locator(".e07-zone").count() == 1 and "AJOUT" in page.locator(".e07-zone").inner_text()
    written = page.locator("#doc-modified").is_visible()
    assert questions or kept or written, (
        "the back button « Corriger » closed the modified paragraph without a question: "
        "the text typed is lost and nothing was written")


def test_back_button_asks_once_and_accepted_closes_the_zone(page, ui):
    """The question is asked once per click; refused the zone stays with its text, accepted it closes."""
    answers = iter([False, True])
    questions = []

    def answer(dialog):
        questions.append(dialog.message)
        if next(answers):
            dialog.accept()
        else:
            dialog.dismiss()

    page.on("dialog", answer)
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.click_command(page, "Modifier le paragraphe")
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 200 / 595, box["y"] + box["height"] * 150 / 842)
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    zone.click()
    page.keyboard.press("End")
    page.keyboard.type(" AJOUT")
    back = page.locator("#panel-slot").get_by_role("button", name="Retour à Corriger", exact=True)

    back.click()
    page.wait_for_timeout(300)
    assert questions == ["Abandonner le texte en cours de modification\u00a0?"], questions
    expect(zone).to_contain_text("AJOUT")  # refused: the zone stays with its text
    expect(back).to_be_visible()

    back.click()
    page.wait_for_timeout(300)
    assert len(questions) == 2, questions  # one question per click, never two
    expect(page.locator(".e07-zone")).to_have_count(0)  # accepted: the zone closes
    expect(page.locator("#panel-slot")).to_be_hidden()  # the list of Corriger is back
    expect(page.locator("#doc-modified")).to_be_hidden()  # nothing written
