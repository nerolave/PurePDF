"""Step 05, defect found by the ergonomics pass (tour 2): Ctrl+Z pressed while
"Reconnaissance Textuelle du document (OCR)" runs undoes the OCR the moment it ends, and the page still says
the pages were recognised.

While the OCR runs, the button "Reconnaissance Textuelle du document (OCR)" is disabled and "Annuler" is
disabled too on a document just opened (nothing to undo yet), but the shortcut Ctrl+Z
still sends POST /api/document/undo. The request waits for the document lock, then
undoes the operation that just finished: the OCR. The page shows "6 pages reconnues
(1, 2, 3, 4, 5, 6)." while the document has no text at all, is not marked modified, and
"Rétablir" is enabled: the message of recipe 4 is false, and recipe 7 (document marked
modified at the end) does not hold.

Expected: either Ctrl+Z does nothing while the OCR runs (the document keeps its
recognised layer, as the message says), or, if the undo goes through, the page does not
leave a message saying the pages were recognised.
"""

from __future__ import annotations

import re

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document
from fixtures import e05_pdfs
from test_e05_corriger import open_pdf, scan_page, tess  # noqa: F401

# the message of a reading under way (fix ocr-progression): « en cours… », then its share
RUNNING = re.compile(r"^Reconnaissance du texte en cours(…|\u00a0: \d+\u00a0%, \d+ pages? sur \d+)$")


def six_page_scan() -> bytes:
    doc = pymupdf.open()
    for _ in range(6):
        doc.insert_pdf(pymupdf.open("pdf", e05_pdfs.gray_png_pdf()))
    return doc.tobytes()


def test_ctrl_z_during_the_ocr_leaves_a_false_message(scan_page, ui):
    page = scan_page
    open_pdf(page, ui, "six.pdf", six_page_scan(), pages=6)
    # precondition, read on the decor: a document just opened, no text, nothing to undo
    with document.locked() as doc:
        assert all(p.get_text() == "" for p in doc)
    expect(page.get_by_role("button", name="Annuler", exact=True)).to_be_disabled()

    button = ui.command(page, "Reconnaissance Textuelle du document (OCR)")
    button.click()
    # precondition: the OCR is running when Ctrl+Z is pressed
    expect(button).to_be_disabled()
    expect(page.locator(".message.info").last).to_have_text(RUNNING)
    page.locator("#viewer").click(position={"x": 4, "y": 4})
    page.keyboard.press("Control+z")
    pressed_while_running = button.is_disabled()

    expect(button).to_be_enabled(timeout=60000)
    page.wait_for_timeout(1500)  # leave the queued undo the time to land
    assert pressed_while_running, "the OCR ended before Ctrl+Z: the test exercised nothing"

    with document.locked() as doc:
        text = "".join(p.get_text() for p in doc)
    claims = [m for m in page.locator(".message").all_inner_texts() if "reconnue" in m]
    assert text.strip() or not claims, (
        f"the page says {claims!r} but the document has no recognised text left "
        f"(modified shown: {page.locator('#doc-modified').is_visible()}, "
        f"Rétablir enabled: {page.get_by_role('button', name='Rétablir').is_enabled()})")
    # step 23: the shortcut waits for the operation and says so; the OCR stays, marked modified
    assert text.strip(), "the undo sent during the OCR undid it"
    expect(page.locator(".message.info", has_text="attendez qu'elle finisse pour annuler.")).to_have_count(1)
    expect(page.locator("#doc-modified")).to_be_visible()
