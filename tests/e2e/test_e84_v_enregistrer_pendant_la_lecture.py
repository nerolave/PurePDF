"""Step 84, validation: « Enregistrer » and a save under another name during a reading, from the page.

The files written hold the document without the text still being read, the reading goes on, its text
is then a change not saved, and « Annuler » gives back the reading, then the change made before it.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

import test_e84_avancement as base
from app.engine import document
from fixtures import e41_pdfs as F
from test_e84_avancement import RECOGNISE, STRIP, slow_ocr  # noqa: F401


def _facts(doc) -> tuple:
    return doc[0].rotation, ["Total" in page.get_text() for page in doc]


def _on_disk(path) -> tuple:
    with pymupdf.open(path) as doc:
        return _facts(doc)


def _open_document() -> tuple:
    with document.locked() as doc:
        return _facts(doc)


def test_a_save_during_the_reading_loses_nothing(monkeypatch, slow_ocr, make_page, server, ui, tmp_path):  # noqa: F811
    monkeypatch.setattr(base, "STEP", 2)
    source, other = tmp_path / "scan.pdf", tmp_path / "autre.pdf"
    source.write_bytes(F.scan_pdf(3, size=(300, 424)))
    page = make_page(server)
    page.evaluate("(p) => void Editor._openPath(p)", str(source))
    ui.wait_open(page, "scan.pdf", 3)
    page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}).then(() => Editor.refresh())")
    expect(page.locator("#doc-modified")).to_be_visible()
    ui.command(page, RECOGNISE).click()
    expect(page.locator(STRIP)).to_be_visible()
    page.keyboard.press("Control+s")
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré", timeout=3000)
    page.evaluate("(p) => void Editor.api('/api/document/save', {json: {path: p}}).then(() => Editor.refresh())", str(other))
    expect(page.locator("#doc-name")).to_have_text("autre.pdf")
    assert page.evaluate("window.EditorOcr.reading()"), "precondition: the reading is over already"
    assert _on_disk(source) == _on_disk(other) == (90, [False] * 3)
    expect(page.locator(".message.success").last).to_have_text("3 pages reconnues (1, 2, 3).", timeout=30000)
    expect(page.locator("#doc-modified")).to_be_visible()
    page.keyboard.press("Control+s")
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert _on_disk(source) == (90, [False] * 3) and _on_disk(other) == (90, [True] * 3)
    page.keyboard.press("Control+z")
    expect(page.locator(".message.info").last).to_have_text("Opération annulée\u00a0: reconnaissance du texte.")
    assert _open_document() == (90, [False] * 3)
    page.keyboard.press("Control+z")
    expect(page.locator("#btn-undo")).to_be_disabled()
    assert _open_document() == (0, [False] * 3)
