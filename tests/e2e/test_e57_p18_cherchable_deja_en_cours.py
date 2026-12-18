"""Step 57, point 18 (defect B01 of step 54): « Rendre cherchable » chosen again while the text of
the PDF is being recognised shows the tooltip of the button as an error.

Defect: ``searchableHere`` (app/static/assembler.js) waited 8 s for « Reconnaissance Textuelle du document (OCR) » to be
enabled, then showed ``button.title`` as an error: « Reconnaissance Textuelle du document (OCR) des pages scannées
(français et anglais) », which says neither that a reading is running nor what to do.

Expected: the page says that a reading is already running (a message of information), and no
error made of the tooltip of the button shows; the first reading goes on and ends well.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from playwright.sync_api import expect

from app.engine import ocr
from fixtures import e05_pdfs, e54_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

# the message of a reading under way (fix ocr-progression): « en cours… », then its share
RUNNING = re.compile(r"^Reconnaissance du texte en cours(…|\u00a0: \d+\u00a0%, \d+ pages? sur \d+)$")

TOOLTIP = "Lire le texte de chaque page et ajouter celui qui manque (français et anglais)"


def test_searchable_again_while_reading_says_a_reading_runs(monkeypatch, make_page, server, ui, tmp_path):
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
    try:
        expect(page.locator(".message.info").last).to_have_text(RUNNING, timeout=20000)
    except AssertionError as error:
        raise RuntimeError("precondition: the first reading did not start") from error
    page.wait_for_function("() => document.getElementById('tool-ocr-recognise').disabled")
    if len(held) != 1:
        raise RuntimeError("precondition: one reading held")

    # « Rendre cherchable » chosen again on the same PDF (the call the tab gets)
    page.evaluate("(p) => { Editor.e54.searchable(p); }", str(scan))
    said = page.locator(".message.info", has_text="déjà en cours")
    try:
        expect(said).to_have_count(1, timeout=15000)
        errors = page.locator(".message.error").all_text_contents()
    finally:
        held[0].continue_()
    expect(page.locator(".message.success").last).to_contain_text("reconnue", timeout=60000)
    assert TOOLTIP not in [e.strip() for e in errors], errors
    assert len(held) == 1, "a second reading was asked"
