"""Step 25, B36 (05/B03): « Reconnaissance Textuelle du document (OCR) » turned off « Corriger le scan » in silence.

On a scan not recognised yet, « Corriger le scan » then a click on a word says « Utilisez
« Reconnaissance Textuelle du document (OCR) » d'abord. ». A click on « Reconnaissance Textuelle du document (OCR) » then turned the
tool off (aria-pressed false, during the reading the button is disabled and update() left
the tool): the next click on a word did nothing, without a message.

Expected: the tool stays on through the reading the message has just proposed, and the
next click on a word chooses it.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e05_pdfs
from test_e05_corriger import activate, click_at, displayed, open_pdf, recognised, scan_page, tess  # noqa: F401


def test_correction_tool_stays_on_through_the_reading(scan_page, ui, recognised):
    page = scan_page
    open_pdf(page, ui, "g.pdf", e05_pdfs.gray_png_pdf())
    tool = activate(page, ui=ui)
    # the place of « numéro » once recognised: the same image, so the same place
    r, width = displayed(recognised["gray_png"], "numéro")
    click_at(page, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, width)
    expect(page.locator(".message.error").last).to_contain_text("Reconnaissance Textuelle du document (OCR)")
    ui.command(page, "Reconnaissance Textuelle du document (OCR)").click()
    expect(page.locator(".message.success").last).to_contain_text("1 page reconnue", timeout=60000)
    expect(tool).to_have_attribute("aria-pressed", "true")
    click_at(page, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, width)
    expect(page.get_by_label("Texte corrigé")).to_have_value("numéro")
