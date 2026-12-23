"""Step 84, points 1 and 2: the share of a long reading stays in view, and « Le document ne répond
plus depuis x s » does not show while the reading goes on.

Before, the reading held the document lock and its call had no reply for more than 5 s: the banner
of step 31 came over a document that was only being read. The OCR is made up and slowed here
(``STEP`` seconds per page, longer than the 5 s of the banner); the real OCR, which also held the
interpreter of the server, is in tests/test_e84_moteur.py.
"""

from __future__ import annotations

import re
import time

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, ocr, scanedit
from fixtures import e05_pdfs
from fixtures import e41_pdfs as F

R = pymupdf.Rect
STEP = 6.5  # s per page read: more than STUCK_MS of core.js
BANNER = "#stuck-banner"
STRIP = "#e84-progress"
RECOGNISE = "Reconnaissance Textuelle du document (OCR)"
WATCH = """() => {
  window.__e84 = {banner: 0, hidden: 0, texts: []};
  const look = () => {
    const banner = document.getElementById('stuck-banner');
    if (!banner.hidden) window.__e84.banner += 1;
    const strip = document.getElementById('e84-progress');
    const text = strip && strip.getClientRects().length ? strip.textContent : '';
    const busy = window.EditorOcr.reading();
    if (busy && !text) window.__e84.hidden += 1;
    if (text && !window.__e84.texts.includes(text)) window.__e84.texts.push(text);
  };
  setInterval(look, 50);
}"""


@pytest.fixture
def slow_ocr(monkeypatch):
    def words(page, _tessdata):
        time.sleep(STEP)
        return [(R(20, 20, 60, 32), "Total")]

    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(ocr, "_ocr_words", words)


def _open(page, ui, pages: int, name: str = "scan.pdf") -> None:
    ui.open_bytes(page, name, F.scan_pdf(pages, size=(300, 424)))
    ui.wait_open(page, name, pages)


def _share(done: int, total: int) -> str:
    return (f"Reconnaissance du texte en cours\u00a0: {100 * done // total}\u00a0%, "
            f"{done} {'pages' if done > 1 else 'page'} sur {total}")


def test_the_share_stays_in_view_and_the_banner_never_shows(slow_ocr, make_page, server, ui):
    page = make_page(server)
    _open(page, ui, 3)
    button = ui.command(page, RECOGNISE)
    expect(button).to_be_enabled()
    page.evaluate(WATCH)
    button.click()
    strip = page.locator(STRIP)
    expect(strip).to_be_visible()
    # another task, the panel closed: the share stays
    ui.open_task(page, "Pages")
    # the page goes on meanwhile: the document answers during the reading
    page.wait_for_timeout(1000)
    began = time.monotonic()
    page.evaluate("Editor.refresh()")
    assert time.monotonic() - began < 3, "the document waited for the page being read"
    expect(page.locator(".message.success").last).to_have_text("3 pages reconnues (1, 2, 3).", timeout=60000)
    expect(strip).to_be_hidden()
    seen = page.evaluate("window.__e84")
    assert seen["banner"] == 0, "the banner of a blocked document showed during the reading"
    assert seen["hidden"] == 0, "the share was out of view during the reading"
    assert seen["texts"][:3] == [_share(0, 3), _share(1, 3), _share(2, 3)]


def test_the_banner_still_shows_when_the_engine_is_blocked_during_a_reading(slow_ocr, make_page, server, ui):
    page = make_page(server)
    _open(page, ui, 2)
    ui.command(page, RECOGNISE).click()
    expect(page.locator(STRIP)).to_be_visible()
    # the progress has no reply any more: nothing says that the reading goes on
    held, blocked = [], [True]
    page.route("**/api/ocr/progress", lambda route: held.append(route) if blocked else route.continue_())
    expect(page.locator(BANNER)).to_be_visible(timeout=9000)
    expect(page.locator("#stuck-late")).to_have_text(re.compile(r"ne répond plus depuis \d+ s\."))
    blocked.clear()
    for route in held:
        route.continue_()
    expect(page.locator(BANNER)).to_be_hidden(timeout=4000)
    expect(page.locator(".message.success").last).to_have_text("2 pages reconnues (1, 2).", timeout=40000)


def test_a_change_asked_during_the_reading_is_refused_and_said(slow_ocr, make_page, server, ui):
    page = make_page(server)
    _open(page, ui, 1)
    ui.command(page, RECOGNISE).click()
    expect(page.locator(STRIP)).to_be_visible()
    code = page.evaluate("""() => Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}})
        .then(() => 'done', (e) => e.code)""")
    assert code == "input_kept"
    expect(page.locator(".message.warning").last).to_have_text(
        "Reconnaissance du texte en cours\u00a0: attendez sa fin avant de modifier le document.")
    expect(page.locator(".message.success").last).to_have_text("1 page reconnue (1).", timeout=30000)
    with document.locked() as doc:
        assert doc[0].rotation == 0 and "Total" in doc[0].get_text()


def test_another_document_opened_during_the_reading_is_left_alone(slow_ocr, make_page, server, ui):
    page = make_page(server)
    page.on("dialog", lambda d: d.accept())
    _open(page, ui, 3)
    ui.command(page, RECOGNISE).click()
    expect(page.locator(STRIP)).to_be_visible()
    began = time.monotonic()
    _open(page, ui, 1, "autre.pdf")
    assert time.monotonic() - began < 4, "the opening waited for the reading"
    expect(page.locator(STRIP)).to_be_hidden()
    page.wait_for_timeout(int(STEP * 1000) + 1000)  # the page under way ends, then the reading stops
    with document.locked() as doc:
        assert doc.page_count == 1 and not doc[0].get_text().strip()
    assert not [t for t in page.locator("#messages > .message").all_inner_texts()
                if "reconnue" in t or "a changé" in t]
    expect(ui.command(page, RECOGNISE)).to_be_enabled()


def test_the_conversion_of_corriger_shows_its_share_too(monkeypatch, make_page, server, ui):
    def lines(_page, _tessdata, prepare=None):
        time.sleep(STEP)
        return []

    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(scanedit.ocr, "ocr_lines_apart", lines, raising=False)
    monkeypatch.setattr(scanedit.ocr, "ocr_lines", lines)
    page = make_page(server)
    _open(page, ui, 2)
    ui.open_task(page, "Corriger")
    page.evaluate(WATCH)
    page.evaluate("void window.EditorScanEdit.convert('all', 0)")
    strip = page.locator(STRIP)
    expect(strip).to_have_text("Conversion du texte en cours\u00a0: 0\u00a0%, 0 page sur 2")
    ui.open_task(page, "Pages")
    expect(strip).to_have_text("Conversion du texte en cours\u00a0: 50\u00a0%, 1 page sur 2", timeout=15000)
    expect(strip).to_be_hidden(timeout=15000)
    assert page.evaluate("window.__e84.banner") == 0
