"""Step 25, B27 (04/B06): a click on another word while « Remplacer » is on its way.

Entrée on « Avoir », then a click on « mois » before the answer: at the answer, the
panel and the frame of « mois » were closed (clearSelection after the answer, then the
change of revision). Nothing was written wrongly, but the word chosen was lost.

Expected: the word chosen after the sending stays chosen (panel, field, frame), and a
correction of it then succeeds, without the message of a changed document. The same
holds for « Corriger le scan ».
"""

from __future__ import annotations

from playwright.sync_api import expect

from app.engine import document
from fixtures import e04_pdfs, e25_p2_pdfs
from test_e04_selection import activate, click_word, open_pdf
from test_e05_corriger import activate as activate_scan, displayed, click_at, recognised, scan_page, tess  # noqa: F401
from test_e05_corriger import open_pdf as open_scan


def _record_dialogs(page):
    """Every question asked, accepted as the user of the report did; the typed text is on its
    way, so after the fix no question « Abandonner le texte » comes at all."""
    seen = []
    page.on("dialog", lambda d: (seen.append(d.message), d.accept()))
    return seen


def _text():
    with document.locked() as doc:
        return doc[0].get_text()


def test_word_chosen_during_a_replace_stays_chosen(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    dialogs = _record_dialogs(page)
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    expect(field).to_have_value("Facture")
    field.fill("Avoir")
    e25_p2_pdfs.watch_fetch(page, ["/api/textedit/replace"], held="/api/textedit/replace")
    field.press("Enter")
    page.wait_for_function("(window.__e25calls['/api/textedit/replace'] || 0) === 1")
    click_word(page, data, "mois")
    expect(field).to_have_value("mois")
    page.evaluate("window.__e25release()")
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    e25_p2_pdfs.settle(page)
    assert "Avoir" in _text()
    expect(field).to_be_visible()
    expect(field).to_have_value("mois")
    expect(page.locator("#textedit-frame")).to_be_visible()
    field.fill("an")
    field.press("Enter")
    expect(page.locator(".message.success")).to_have_count(2)
    e25_p2_pdfs.settle(page)
    assert page.locator(".message.error").all_inner_texts() == []
    text = _text()
    assert "an" in text.split() and "mois" not in text
    assert dialogs == [], f"questions asked while the typed text was on its way: {dialogs!r}"


def test_scan_word_chosen_during_a_fix_stays_chosen(scan_page, ui, recognised):
    page = scan_page
    data = recognised["gray_png"]
    open_scan(page, ui, "g.pdf", data)
    activate_scan(page, ui=ui)
    dialogs = _record_dialogs(page)
    field = page.get_by_label("Texte corrigé")

    def choose(word):
        r, width = displayed(data, word)
        click_at(page, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, width)
        expect(field).to_have_value(word)

    choose("numéro")
    field.fill("ZZZZ")
    e25_p2_pdfs.watch_fetch(page, ["/api/ocr/fix"], held="/api/ocr/fix")
    field.press("Enter")
    page.wait_for_function("(window.__e25calls['/api/ocr/fix'] || 0) === 1")
    choose("Montant")
    page.evaluate("window.__e25release()")
    expect(page.locator(".message.success").last).to_have_text("Mot du scan corrigé.", timeout=30000)
    e25_p2_pdfs.settle(page)
    expect(field).to_be_visible()
    expect(field).to_have_value("Montant")
    expect(page.locator("#ocr-frame")).to_be_visible()
    assert page.locator(".message.error").all_inner_texts() == []
    assert dialogs == [], f"questions asked while the typed text was on its way: {dialogs!r}"
