"""Step 28, ergonomics (recette 28, point 5): after « Valider » refused because the text would leave
the page, the focus goes back to the field of the case.

Defect: a click on the button « Valider » of the panel « Mise en forme » for a case whose text would
leave the page shows the message « Le texte sortirait de la page : réduisez-le ... » and keeps the case
open, but the focus stays on the button « Valider ». The keys the user presses next to shorten the
text (Retour arrière, Suppr, letters) go nowhere: he has to click into the case again. Ctrl+Entrée
keeps the focus in the field, and the buttons Gras, Italique and Police give it back to the field:
only the refusal of « Valider » leaves it on the button.

Expected: once the refusal is shown, the focus is in the field of the open case, so that Retour
arrière shortens the text at once.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e27_pinceau_texte import AREA, CASE, arm, bar, lay, open_doc

MESSAGE = "Le texte sortirait de la page"
TEXT = "Un début puis une suite bien trop longue"


def test_focus_back_in_the_case_after_valider_refused_off_page(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.6, 0.3, TEXT)
    bar(page).get_by_label("Taille").fill("24")
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    # precondition: the refusal of step 28 happened, the case is still open with its text
    page.locator(".message.error").last.wait_for()
    if MESSAGE not in page.locator(".message.error").last.inner_text() or page.locator(CASE).count() != 1:
        raise RuntimeError("precondition: « Valider » was not refused as off the page")
    field = case.get_by_role("textbox", name=AREA)
    expect(field).to_be_focused(timeout=2000)
    page.keyboard.press("Backspace")
    expect(field).to_have_text(TEXT[:-1])
