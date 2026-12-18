"""Step 25, B12 (02/B05): the path dialog of « Extraire », « PDF vers Word » and « PDF vers
images » is entitled « Enregistrer sous ».

Defect: ``#save-dialog`` of ``core.js``, reused by ``pages.js``, always said « Enregistrer
sous », as for the save of the document; for PDF to images it asked for a .png name while
several files ``<name>_p001.png`` are written.

Expected (browser only): a title that names the writing apart, and for PDF to images a
sentence saying that each page gets its own file; « Enregistrer sous » keeps its title and
has no such sentence.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as e02
from fixtures import e25_m3_pdfs as f


def _title(page):
    dialog = page.locator("#save-dialog")
    expect(dialog).to_be_visible()
    return dialog.locator("h2").inner_text()


def _close(page):
    page.locator("#save-dialog").get_by_role("button", name="Fermer", exact=True).last.click()
    expect(page.locator("#save-dialog")).to_be_hidden()


@pytest.mark.parametrize("what,title,hint", [
    ("extract", "Enregistrer dans un nouveau PDF", None),
    ("word", "Convertir en Word", None),
    ("images", "Convertir en images PNG", "_p001"),
])
def test_each_writing_apart_has_its_own_title(page, ui, what, title, hint):
    e02.open_doc(page, f.words_pdf(), "doc.pdf")
    if what == "extract":
        e02.thumb(page, 1).click(button="right")
        page.get_by_role("menuitem", name="Enregistrer dans un nouveau PDF", exact=True).click()
    elif what == "word":
        ui.command(page, "PDF vers Word").click()
        page.locator("#pages-word-dialog button[value=ok]").click()  # step 53: confirm the scope window
    else:
        ui.command(page, "PDF vers images").click()
        page.get_by_role("dialog", name="PDF vers images").get_by_role(
            "button", name="Choisir le fichier").click()
    assert _title(page) == title
    expect(page.get_by_role("dialog", name=title)).to_be_visible()
    if hint:
        expect(page.locator("#save-hint")).to_be_visible()
        expect(page.locator("#save-hint")).to_contain_text(hint)
    else:
        expect(page.locator("#save-hint")).to_be_hidden()
    _close(page)
    # the save of the document, opened after, keeps its own title and no sentence
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    assert _title(page) == "Enregistrer sous"
    expect(page.locator("#save-hint")).to_be_hidden()
