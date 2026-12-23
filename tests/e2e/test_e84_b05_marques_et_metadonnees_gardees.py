"""Step 84, B05 (review): the marks of « Cocher » not written yet and the metadata typed while a text
is read were dropped at its end; a save then was refused as long as metadata were typed."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e08_cocher_page as cocher
import test_e84_avancement as base
from app.engine import document
from fixtures import e41_pdfs as F
from test_e84_avancement import RECOGNISE, slow_ocr  # noqa: F401

DONE = "2 pages reconnues (1, 2)."


def _done(page):
    expect(page.locator("#messages > .message").filter(has_text=DONE)).to_have_count(1, timeout=20000)
    page.wait_for_timeout(800)


def test_the_marks_stay_and_are_written_after_the_reading(monkeypatch, slow_ocr, make_page, server, ui):  # noqa: F811
    monkeypatch.setattr(base, "STEP", 3)
    page = make_page(server)
    ui.open_bytes(page, "scan.pdf", F.scan_pdf(2))
    ui.wait_open(page, "scan.pdf", 2)
    cocher._arm(page, ui=ui)
    page.evaluate("() => { window.__read = window.EditorOcr.recognise(); }")
    page.wait_for_function("window.EditorOcr.reading()")
    page.locator("#page-image").click(position={"x": 60, "y": 60})
    expect(cocher._marks(page)).to_have_count(1)
    assert page.evaluate("window.EditorOcr.reading()"), "precondition"
    _done(page)
    expect(cocher._marks(page)).to_have_count(1)
    page.get_by_role("button", name="Écrire les marques").click()
    expect(page.locator("#messages")).to_contain_text("1 marque écrite")


@pytest.mark.parametrize("then", ["wait", "apply", "save", "hidden"])
def test_the_metadata_typed_are_kept_or_written(then, monkeypatch, slow_ocr, make_page, server, ui, tmp_path):  # noqa: F811
    monkeypatch.setattr(base, "STEP", 3)
    path = tmp_path / "scan.pdf"
    path.write_bytes(F.scan_pdf(2))
    page = make_page(server)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    ui.wait_open(page, "scan.pdf", 2)
    ui.open_task(page, "Structure")
    title = page.locator("#structure-title")
    expect(title).to_be_visible()
    page.evaluate("() => { window.__read = window.EditorOcr.recognise(); }")
    page.wait_for_function("window.EditorOcr.reading()")
    title.fill("Mon titre")
    if then == "apply":
        page.get_by_role("button", name="Appliquer les métadonnées").click()
    elif then == "save":
        page.keyboard.press("Control+s")
    elif then == "hidden":
        ui.open_task(page, "Pages")
    page.wait_for_timeout(300)
    assert page.evaluate("window.EditorOcr.reading()"), "precondition"
    _done(page)
    if then in ("wait", "hidden"):
        if then == "hidden":
            ui.open_task(page, "Structure")
        expect(title).to_have_value("Mon titre")
        page.get_by_role("button", name="Appliquer les métadonnées").click()
    if then == "save":
        expect(page.locator("#messages")).to_contain_text("Document enregistré", timeout=10000)
        with pymupdf.open(path) as saved:
            assert saved.metadata["title"] == "Mon titre"
    page.wait_for_timeout(800)
    with document.locked() as doc:
        assert doc.metadata["title"] == "Mon titre", page.locator("#messages > .message").all_inner_texts()
