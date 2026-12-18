"""Step 25, B37 (05/B08): a fast double Entrée on a word of a recognised scan.

« Corriger le texte » on a word of a scan corrects it as « Corriger le scan » does
(/api/ocr/fix). Two presses of Entrée sent before the first answer made two calls: one
correction, right, then the error ocr_stale « Le document a changé depuis le choix du
mot » next to « Texte remplacé. ». Same cause as 04/B05 (B26): no lock while the
correction is on its way. The field of « Corriger le scan » itself had the same gap.

Expected: one correction, one message of success, no error, for both tools.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import document
from fixtures import e25_p2_pdfs
from test_e05_corriger import activate, displayed, click_at, open_pdf, recognised, scan_page, tess  # noqa: F401


def _words():
    with document.locked() as doc:
        return doc[0].get_text().split()


@pytest.mark.parametrize("tool", ["Corriger le texte", "Corriger le scan"])
def test_double_enter_on_a_scan_word_corrects_once_without_error(scan_page, ui, recognised, tool):
    page = scan_page
    data = recognised["gray_png"]
    open_pdf(page, ui, "g.pdf", data)
    button = ui.command(page, tool)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    r, width = displayed(data, "numéro")
    click_at(page, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, width)
    field_id = "textedit-input" if tool == "Corriger le texte" else "ocr-input"
    field = page.locator("#" + field_id)
    expect(field).to_have_value("numéro")
    field.fill("ZZZZ")
    e25_p2_pdfs.watch_fetch(page, ["/api/ocr/fix"])
    e25_p2_pdfs.double_enter(page, field_id)
    expect(page.locator(".message.success").last).to_have_text(
        "Texte remplacé." if tool == "Corriger le texte" else "Mot du scan corrigé.", timeout=30000)
    e25_p2_pdfs.settle(page)
    errors = page.locator(".message.error").all_inner_texts()
    assert errors == [], f"error messages after a double Entrée: {errors!r}"
    assert e25_p2_pdfs.calls(page, "/api/ocr/fix") == 1
    words = _words()
    assert words.count("ZZZZ") == 1 and "numéro" not in words
    assert page.evaluate("Editor.state.doc.undo_label") == "Correction du scan"
