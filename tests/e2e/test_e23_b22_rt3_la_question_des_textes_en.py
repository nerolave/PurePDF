"""Step 23, B22 (RT3): the question of the texts in progress, read against the writing charter.

Defect: with a single text pending, the sentence of the question speaks in the singular since B05
of step 21 (« 1 texte est en attente, page 1. « Oui » le valide, « Non » l'abandonne. »), but its
title still says « Appliquer les textes en attente ? »: the plural speaks of one text, the very
agreement fault B05 fixed in the sentence.

Expected (recette 23, point 12): the question follows the charter (sections 2 and 3), the singular
agreement included: with one text, its title and its sentence speak of one text; with several,
of several.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C

DIALOG = "#input-dialog"


def question(page):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    dialog = page.locator(DIALOG)
    expect(dialog).to_be_visible()
    return dialog


def test_one_pending_text_title_and_sentence_in_the_singular(page, ui):
    C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Seul")
    dialog = question(page)
    expect(dialog.locator("#input-text")).to_have_text(
        "1 texte est en attente, page 1. « Oui » le valide, « Non » l'abandonne.")
    expect(dialog.get_by_role("heading")).to_have_text("Appliquer le texte en attente\u00a0?")
    expect(page.get_by_role("dialog", name="Appliquer le texte en attente\u00a0?")).to_be_visible()


def test_two_pending_texts_title_and_sentence_in_the_plural(page, ui):
    C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Un")
    T._go(page, 1)
    C.lay(page, 0.3, 0.3, "Deux")
    dialog = question(page)
    expect(dialog.locator("#input-text")).to_have_text(
        "2 textes sont en attente, pages 1 et 2. « Oui » les valide, « Non » les abandonne.")
    expect(dialog.get_by_role("heading")).to_have_text("Appliquer les textes en attente\u00a0?")
