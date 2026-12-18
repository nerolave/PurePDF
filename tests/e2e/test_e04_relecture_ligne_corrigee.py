"""Step 04, defect found by the closing ergonomics pass of turn 8: a corrected line no longer reads back.

On the line "Montant 150 000 euros", three corrections in the page (150 -> 175, 000 -> 500,
euros -> EUR) all succeed and the screen shows "Montant 175 500 EUR". But the text of the
file, read in the order it is drawn (what MuPDF search and copy give by default), is
"Montant \\n \\n \\n...\\n 175 500 EUR": the new words come after every other line of the page,
and the spaces of the old words stay drawn under the spaces of the new text. Searching
"Montant 175 500 EUR" in the saved file finds nothing, where "Montant 150 000 euros" was
found once in the original.

Expected: after the corrections, the saved file finds "Montant 175 500 EUR" once by
``page.search_for`` and its text, in drawing order, holds that line whole.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e04_pdfs
from test_e04_selection import activate, click_word, open_pdf

LINE = "Montant 150 000 euros"
NEW_LINE = "Montant 175 500 EUR"


def _pdf(font: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    name = "helv"
    if font == "arial":
        page.insert_font(fontname="F0", fontfile=e04_pdfs.ARIAL)
        name = "F0"
    page.insert_text((72, 88), "Ligne au-dessus serrée", fontsize=12, fontname=name)
    page.insert_text((72, 100), LINE, fontsize=12, fontname=name)
    page.insert_text((72, 112), "Ligne au-dessous serrée", fontsize=12, fontname=name)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _correct(page, data, word, new):
    page.evaluate("document.querySelectorAll('#messages .message').forEach(m => m.dataset.seen = '1')")
    click_word(page, data, word)
    field = page.get_by_label("Nouveau texte")
    expect(page.locator("#panel-textedit")).to_be_visible()
    expect(field).to_have_value(word)
    field.fill(new)
    field.press("Enter")
    expect(page.locator("#messages .message.success:not([data-seen])")).to_have_text("Texte remplacé.")


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    dialog = page.get_by_role("dialog", name="Enregistrer sous")
    expect(dialog).to_be_visible()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("button", name="Valider").click()
    expect(dialog).to_be_hidden()
    expect(page.locator("#doc-modified")).to_be_hidden()
    expect(page.locator("#doc-name")).to_have_text(path.name)


@pytest.mark.parametrize("font", ["helv", "arial"])
def test_three_corrections_on_one_line_read_back_whole(page, ui, tmp_path, font):
    data = _pdf(font)
    # Precondition: the original line is found once, whole.
    doc = pymupdf.open("pdf", data)
    assert len(doc[0].search_for(LINE)) == 1
    # The spaces of the Arial file (ToUnicode of insert_font) read U+00A0, in the
    # original line as well: lines are compared with their spaces made plain.
    if LINE not in doc[0].get_text().replace("\xa0", " "):
        raise RuntimeError("precondition: the original line does not read whole")
    doc.close()

    open_pdf(page, ui, "montant.pdf", data)
    activate(page, ui=ui)
    _correct(page, data, "150", "175")
    _correct(page, data, "000", "500")
    _correct(page, data, "euros", "EUR")
    target = tmp_path / "corrige.pdf"
    _save_as(page, target)

    out = pymupdf.open(target)
    words = [w[4] for w in out[0].get_text("words") if 90 < (w[1] + w[3]) / 2 < 98]
    # Precondition: the words themselves are right (screen and word extraction agree).
    assert words == ["Montant", "175", "500", "EUR"], words
    text = out[0].get_text()
    found = len(out[0].search_for(NEW_LINE))
    out.close()
    assert found == 1, f"search finds {found} time(s); text in drawing order: {text!r}"
    assert NEW_LINE in text.replace("\xa0", " "), repr(text)
