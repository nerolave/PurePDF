"""B01 (step 06, major): the test of the executable ran no recognition.

test_e06_executable.py only read /api/ocr/status: a frozen bundle missing a module
of Tesseract or reading its languages elsewhere would have passed. Recipe 20: the
OCR is available in the launched copy, its languages taken in the tessdata folder
beside the executable.

Expected: in a launched copy of the executable (clean environment, see
e06_exe_aides), a small scan of tests/fixtures/e05_pdfs.py opened as argument,
"Reconnaissance Textuelle du document (OCR)" clicked in the real window, then "Enregistrer": the file read
back by PyMuPDF holds in get_text() the words of the scan, the accented French one
included (only fra.traineddata reads "numéro").

B04 (decision of the human, 2026-11-14): Windows may block the exe on this PC (its
verdict is not stable), so this test is a non strict xfail on that refusal only; the
same recognition is proved through the pythonw launcher by test_e06_lanceur.py.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e06_exe_aides as aides
from fixtures.e06_exe_aides import BlockedByWindows, built, run_dir  # noqa: F401  (fixtures)
from fixtures import e05_pdfs

pytestmark = aides.exe_only


@pytest.mark.xfail(strict=False, raises=BlockedByWindows, reason="B04 : Windows peut bloquer l'exécutable non signé sur ce PC (verdict instable) ; livraison par le lanceur pythonw, décision de l'humain du 2026-11-14")
def test_executable_recognises_a_scan_and_saves_its_text(run_dir, browser, ui):  # noqa: F811
    pdf = run_dir / "scan.pdf"
    pdf.write_bytes(e05_pdfs.gray_png_pdf())
    # Precondition, read apart: the scan has no text before the OCR.
    with pymupdf.open(pdf) as doc:
        if doc[0].get_text().strip():
            raise RuntimeError("precondition: the scan already holds text")
    cdp_port = aides.free_port()
    proc = aides.launch(run_dir, str(pdf), cdp_port=cdp_port)
    try:
        with aides.window(proc, browser.browser_type, cdp_port) as page:
            expect(page.locator("#doc-name")).to_have_text("scan.pdf", timeout=20000)
            # step 09: the command sits in the task Corriger of the rail, closed at start;
            # ui.command opens that task, then gives the button by its exact name
            button = ui.command(page, "Reconnaissance Textuelle du document (OCR)")
            expect(button).to_be_enabled(timeout=20000)
            button.click()
            expect(page.locator(".message.success").last).to_contain_text("1 page reconnue",
                                                                         timeout=120000)
            expect(page.locator("#doc-modified")).to_be_visible()
            page.locator("#btn-save-menu").click()
            page.locator("#btn-save").click()
            expect(page.locator("#doc-modified")).to_be_hidden(timeout=20000)
        aides.close(proc)
    finally:
        if proc.poll() is None:
            aides.kill(proc)
    aides.no_exe_left(run_dir)
    with pymupdf.open(pdf) as doc:
        text = doc[0].get_text()
    missing = [w for w in e05_pdfs.EXPECTED["gray_png"] if w not in text]
    assert not missing, (missing, text)
