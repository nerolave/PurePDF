"""Step 25, B38 (05/B10): another document opened during the OCR got its message of success.

During « Reconnaissance Textuelle du document (OCR) » on a scan, « Ouvrir » another PDF (the question of the
unsaved changes accepted): once the reading answered, « 1 page reconnue » came under
« Document ouvert : autre.pdf », a message about a document no longer shown.

Expected: no message of the reading once another document replaced the one it read.
The answer of the reading is held in the page until the other document is open, as a slow
reading of six pages lets a user do.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e04_pdfs, e05_pdfs, e25_p2_pdfs
from test_e05_corriger import open_pdf, scan_page, tess  # noqa: F401


def test_no_message_of_the_reading_under_another_document(scan_page, ui):
    page = scan_page
    page.on("dialog", lambda d: d.accept())
    open_pdf(page, ui, "scan.pdf", e05_pdfs.gray_png_pdf())
    e25_p2_pdfs.watch_fetch(page, ["/api/ocr/recognise"], held="/api/ocr/recognise")
    ui.command(page, "Reconnaissance Textuelle du document (OCR)").click()
    page.wait_for_function("(window.__e25calls['/api/ocr/recognise'] || 0) === 1")
    # the reading is done on the server (its answer held in the page): the other document opens
    page.wait_for_function("window.__e25inflight === 1")
    open_pdf(page, ui, "autre.pdf", e04_pdfs.base14_pdf())
    expect(page.locator(".message.success").last).to_have_text("Document ouvert\u00a0: autre.pdf")
    page.evaluate("window.__e25release()")
    e25_p2_pdfs.settle(page)
    page.wait_for_timeout(600)
    texts = page.locator("#messages > .message").all_inner_texts()
    after = texts[next(i for i, t in enumerate(texts) if "Document ouvert\u00a0: autre.pdf" in t) + 1:]
    assert not [t for t in after if "reconnue" in t or "reconnaître" in t], (
        f"messages of the reading after the other document opened: {after!r}")
    expect(page.locator("#doc-name")).to_have_text("autre.pdf")
