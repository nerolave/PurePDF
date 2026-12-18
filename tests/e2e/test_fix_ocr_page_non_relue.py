"""« Reconnaissance Textuelle du document (OCR) »: a page skipped because its text layer did not read back has its own
wording.

The engine (app/engine/ocr.py) leaves such a page as it was and reports it in ``skipped`` with
the reason "layer"; the others are recognised. The defect: app/static/ocr.js labelled every
reason other than "text" as « sans image », and said « Aucune page à reconnaître : chaque page a
déjà du texte ou ne porte pas d'image. » when every page was skipped for that reason.

Expected: the page is said not to have been read reliably, nothing changed on it, singular and
plural, apart from the pages left aside for a good reason; when no page is recognised, the
message says the failure and never that there was nothing to recognise. The reply of
POST /api/ocr/recognise is given by ``page.route`` (the reason "layer" needs a layer that MuPDF
does not read back); the rest of the chain is the real one.
"""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import expect

from app.engine import ocr
from fixtures import e05_pdfs

NOTHING = "Aucun texte nouveau trouvé\u00a0: le texte de chaque page est déjà détecté, ou la page est vide."


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    return make_page(server)


def recognise_with(page, ui, recognised: list[int], skipped: list[dict]) -> None:
    """Open the document of three pages and click « Reconnaissance Textuelle du document (OCR) », the server replying
    ``recognised`` and ``skipped``."""
    ui.open_bytes(page, "m.pdf", e05_pdfs.mixed_pdf())
    ui.wait_open(page, "m.pdf", 3)
    info = page.evaluate("Editor.api('/api/document', { quiet: true })")
    reply = {"info": info, "recognised": recognised, "skipped": skipped, "words": 0}
    page.route("**/api/ocr/recognise", lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps(reply)))
    button = ui.command(page, "Reconnaissance Textuelle du document (OCR)")
    expect(button).to_be_enabled()
    button.click()


def test_one_page_not_read_back_among_pages_recognised(scan_page, ui):
    page = scan_page
    recognise_with(page, ui, [0, 2], [{"page": 1, "reason": "layer"}])
    expect(page.locator(".message.success").last).to_have_text("2 pages reconnues (1, 3).")
    expect(page.locator(".message.warning").last).to_have_text(
        "La page 2 n'a pas pu être lue de façon fiable. Les autres pages sont reconnues.")
    expect(page.get_by_text("sans image")).to_have_count(0)


def test_several_pages_not_read_back_and_a_page_left_aside(scan_page, ui):
    page = scan_page
    recognise_with(page, ui, [0], [{"page": 1, "reason": "text"}, {"page": 2, "reason": "layer"},
                                    {"page": 3, "reason": "layer"}, {"page": 4, "reason": "layer"}])
    expect(page.locator(".message.success").last).to_have_text(
        "1 page reconnue (1). Page laissée de côté\u00a0: 2 (aucun texte nouveau).")
    expect(page.locator(".message.warning").last).to_have_text(
        "Les pages 3, 4 et 5 n'ont pas pu être lues de façon fiable. L'autre page est reconnue.")
    expect(page.get_by_text("sans image")).to_have_count(0)


def test_every_page_not_read_back_is_a_failure_not_nothing_to_recognise(scan_page, ui):
    page = scan_page
    recognise_with(page, ui, [], [{"page": 0, "reason": "layer"}, {"page": 1, "reason": "layer"}])
    expect(page.locator(".message.error").last).to_have_text(
        "Les pages 1 et 2 n'ont pas pu être lues de façon fiable. Aucune page n'a été reconnue.")
    expect(page.get_by_text(NOTHING)).to_have_count(0)
    expect(page.get_by_text("reconnues (")).to_have_count(0)  # no count of pages read


def test_one_page_not_read_back_and_the_others_with_nothing_to_read(scan_page, ui):
    page = scan_page
    recognise_with(page, ui, [], [{"page": 0, "reason": "layer"}, {"page": 1, "reason": "text"},
                                   {"page": 2, "reason": "no_image"}])
    expect(page.locator(".message.error").last).to_have_text(
        "La page 1 n'a pas pu être lue de façon fiable. Aucune autre page n'est à reconnaître.")
    expect(page.get_by_text(NOTHING)).to_have_count(0)
