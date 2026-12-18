"""Step 23, B18 (B06 of step 21): after « Oui » then a refusal, « Images vers PDF » says nothing changed.

Defect (step 21): a case of « Texte » pending, « Images vers PDF », an image chosen; « Oui » to the
question of the texts writes the text into the document; then the question of the changes not
saved is refused, and the message said « Conversion abandonnée ; le document courant n'a pas
changé. », false since « Oui » has just changed it.

Expected (recette 23, point 10): no message saying that the document did not change once « Oui »
has changed it. The probe of step 21 (tmp/boucle/editeur-pdf-21/t1-ergonomie, not tracked) is kept
here; the message became « Conversion annulée. » with the writing charter (commit 44d84af).
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
from fixtures import e02_pdfs as F

DIALOG = "#input-dialog"


def test_oui_then_conversion_refused_does_not_say_the_document_did_not_change(page, ui):
    asked = C.confirms(page)
    asked["accept"] = False
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Dans le document")
    ui.open_task(page, "Convertir")
    F.pick(page, "Images vers PDF", [("photo.png", F.png_image(), "image/png")])
    expect(page.locator(DIALOG)).to_be_visible()
    page.locator(DIALOG).get_by_role("button", name="Oui", exact=True).click()
    expect(page.locator(".message.info").last).to_contain_text("Conversion")
    # precondition, read apart: Oui wrote the text into the open document, which stayed open
    if [o["settings"]["text"] for o in C.editable(page)] != ["Dans le document"]:
        raise RuntimeError("the pending text was not validated by Oui: " + str(C.editable(page)))
    if page.locator("#doc-name").text_content() != "e19.pdf" or len(asked["asked"]) != 1:
        raise RuntimeError("the question of the changes was not the one refused: " + str(asked["asked"]))
    said = page.locator(".message.info").last.text_content()
    assert "pas changé" not in said, (
        "« Oui » added the text « Dans le document » to the open document, yet the message says: " + said)
    assert "Texte ajouté." in page.locator(".message.success").last.text_content()
