"""Step 22: a double click on « Nouvelle page vierge » asks the question of the changes twice.

Defect: with a PDF open and changed, a double click on the button of the bar (the habit of a
Windows desktop icon) starts two replacements: the question « Le document courant a des
modifications non enregistrées... » is asked twice in a row, and refusing the first one does not
end the gesture. Expected (recette point 9, « les questions habituelles »): one gesture, one
question; the refusal keeps the PDF and nothing more is asked.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
from fixtures import e01_pdfs


def test_double_click_on_the_bar_button_asks_the_changes_question_once(page, ui):
    asked = C.confirms(page)
    ui.open_bytes(page, "trois.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois.pdf", 3)
    T._add(page, ui, "Modification", 0.2, 0.2)
    # precondition, read apart: the PDF is changed and nothing was asked yet
    if not page.evaluate("Editor.state.doc.modified") or asked["asked"]:
        raise RuntimeError(f"precondition: changed PDF, no question yet ({asked['asked']})")
    asked["accept"] = False
    page.locator("#btn-new").dblclick()
    for _ in range(30):
        if asked["asked"]:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(1500)
    expect(page.locator("#doc-name")).to_have_text("trois.pdf")
    assert len(asked["asked"]) == 1, f"{len(asked['asked'])} questions for one double click: {asked['asked']}"
