"""Step 54, point 4 (ergonomics): « Rendre cherchable » chosen again on a PDF whose text is being
recognised shows the tooltip of the button as an error.

Defect: ``searchableHere`` (app/static/assembler.js) waits 8 s for « Reconnaissance Textuelle du document (OCR) » to be
enabled, then shows ``button.title`` as an error. While a reading runs, the button is disabled for
that reason only, and its title is « Reconnaissance Textuelle du document (OCR) des pages scannées (français et
anglais) »: the human reads an « Erreur » that says nothing of what happened (a reading is already
running) nor what to do, while the first reading goes on and ends well.

Expected: no error message made of the tooltip of the button; nothing, or a message that says the
reading is already running.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from playwright.sync_api import expect

from app.engine import ocr
from fixtures import e05_pdfs, e54_pdfs

# the message of a reading under way (fix ocr-progression): « en cours… », then its share
RUNNING = re.compile(r"^Reconnaissance du texte en cours(…|\u00a0: \d+\u00a0%, \d+ pages? sur \d+)$")

TOOLTIP = "Lire le texte de chaque page et ajouter celui qui manque (français et anglais)"


def test_searchable_again_while_reading_shows_no_tooltip_as_error(monkeypatch, make_page, server, ui, tmp_path):
    found = e05_pdfs.tessdata_dir()
    if found is None:  # precondition, apart from the assertion of the defect
        raise RuntimeError("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(found))
    scan = e54_pdfs.write_set(tmp_path / "choix", {"scan.pdf": e05_pdfs.mixed_pdf()})["scan.pdf"]

    held = []
    page = make_page(server, wait_ready=False)
    page.route("**/api/ocr/recognise", lambda route: held.append(route))
    page.goto(server.page_url + "&e54cherchable=" + quote(str(scan), safe=""))
    page.wait_for_function("window.Editor && Editor.ready && Editor.e54")
    ui.wait_open(page, "scan.pdf", 3)

    # precondition: the first reading runs (its message shows, the button is disabled)
    try:
        expect(page.locator(".message.info").last).to_have_text(RUNNING, timeout=20000)
    except AssertionError as error:
        raise RuntimeError("precondition: the first reading did not start") from error
    page.wait_for_function("() => document.getElementById('tool-ocr-recognise').disabled")
    if len(held) != 1 or page.evaluate("document.getElementById('tool-ocr-recognise').title") != TOOLTIP:
        raise RuntimeError("precondition: one reading held, the button with its tooltip")

    # « Rendre cherchable » chosen again on the same PDF (same page call as the tab gets)
    page.evaluate("(p) => { Editor.e54.searchable(p); }", str(scan))
    page.wait_for_timeout(10000)
    errors = page.locator(".message.error").all_text_contents()
    held[0].continue_()
    try:
        expect(page.locator(".message.success").last).to_contain_text("reconnue", timeout=60000)
    except AssertionError as error:
        raise RuntimeError("precondition: the first reading did not end") from error
    assert TOOLTIP not in [e.strip() for e in errors], errors
