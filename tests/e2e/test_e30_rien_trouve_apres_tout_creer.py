"""Step 30, ergonomics validator round 1: after « Tout créer » the panel says nothing was found.

Defect: on the flat form of tests/fixtures/e30_pdfs.py, « Détecter les champs » then « Tout créer »
creates the nine fields; the panel « Champs détectés », still open, then reads « Aucune proposition
trouvée. Page 1 : aucune proposition, aucune ligne, aucun cadre vide ni aucune case n'y a été
trouvé. »: the reason given for an empty page (nothing on it to detect), while nine zones were just
found and turned into fields.

Expected (recette 30, point 2: when it finds none, the panel says so and explains why): the
explanation « nothing found » is kept for a page where the detection found nothing; a page whose
proposals were all created does not say that no line, frame or box was found there.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e30_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
FOUND = '[role=region][aria-label="Champs détectés"]'


def test_a_page_whose_proposals_were_all_created_does_not_say_nothing_was_found(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    found = page.locator(FOUND)
    expect(found).to_contain_text("Page 1 : 9 propositions")
    found.get_by_role("button", name="Tout créer", exact=True).click()
    for _ in range(100):
        if len(page.evaluate("Editor.api('/api/formprep/fields')")["fields"]) == 9:
            break
        page.wait_for_timeout(100)
    else:
        raise RuntimeError("precondition: « Tout créer » creates the nine fields")
    page.wait_for_timeout(500)
    if not found.is_visible():
        return  # the panel closed: nothing misleading is left
    text = found.inner_text()
    assert "aucune ligne, aucun cadre vide ni aucune case" not in text, text
