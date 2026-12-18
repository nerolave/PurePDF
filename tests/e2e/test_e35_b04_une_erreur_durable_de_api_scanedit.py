"""Step 35, B04 (review of the tests, tour 1): a lasting error of GET /api/scanedit/progress kept
the conversion « en cours » for ever.

The page follows a conversion by asking its progress every 250 ms; an answer in error other than a
network failure was asked again without end: the head of « Corriger » kept « Conversion de la
page … » and « Arrêter », and every gesture that changes the document stayed held (« Conversion en
cours »), until the page was loaded again.

Expected: after a few seconds of errors, the page stops following, says it lost the conversion,
gives back the head of the panel and lets the document be changed again.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import ocr, scanedit
from fixtures import e05_pdfs, e35_pdfs


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    return make_page(server)


def test_lasting_progress_error_ends_the_following(scan_page, ui):
    page = scan_page
    ui.open_bytes(page, "lettre.pdf", e35_pdfs.letter(150).data)
    ui.wait_open(page, "lettre.pdf", 1)
    page.route("**/api/scanedit/progress", lambda route: route.fulfill(
        status=500, content_type="application/json", body='{"error": "internal", "detail": "x"}'))
    ui.open_task(page, "Corriger")
    page.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    page.locator("#scanedit-dialog").get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    expect(page.locator("#scanedit-status")).to_be_visible()
    # the following ends within some seconds, said in a message, the head given back
    expect(page.locator("#scanedit-status")).to_be_hidden(timeout=15000)
    expect(page.locator(".message.error").last).to_contain_text("suivi de la conversion")
    expect(page.get_by_role("button", name="Rendre le texte modifiable", exact=True)).to_be_visible()
    scanedit.wait(60)
    # the document may be changed again: a gesture that changes it is no longer held
    code = page.evaluate("""async () => {
        try { await Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}); return 'done'; }
        catch (e) { return e.code; } }""")
    assert code == "done"
