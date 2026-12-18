"""Defect (ergonomics pass, step 21, turn 1): with a single text pending, the question « Appliquer les
textes en attente ? » says « 1 texte est en attente, page 1. « Oui » les valide, « Non » les
abandonne. »: the plural « les » speaks of one text.

Expected: with one text, the sentence agrees in the singular (« le valide », « l'abandonne », or any
wording without a plural pronoun for one text).
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C

DIALOG = "#input-dialog"


class Precondition(Exception):
    pass


def test_one_pending_text_is_spoken_of_in_the_singular(page, ui):
    C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Seul en attente")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    expect(page.locator(DIALOG)).to_be_visible()
    text = page.locator("#input-text").text_content()
    if "1 texte est en attente" not in text:
        raise Precondition("the question does not count one text: " + text)
    assert " les valide" not in text and " les abandonne" not in text, text
