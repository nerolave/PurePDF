"""Fix revue-securite (2026-12-27) in the real pywebview window: the real OCR stopped by its button,
then a redaction whose second question removes what the pages do not show, saved with Ctrl+S.

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (model: tests/e2e/test_e19_fermeture.py)."""

from __future__ import annotations

import os

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
from fixtures import e05_pdfs, e06_pdfs
from test_fix_revue_moteur import SECRET, _telling

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _scan(pages: int) -> bytes:
    ink = pymupdf.open()
    page = ink.new_page()
    for i in range(60):
        page.insert_text((40, 40 + i * 13), "Une ligne de texte pour occuper la lecture " * 2, fontsize=10)
    picture = ink[0].get_pixmap(dpi=200)
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page()
        page.insert_image(page.rect, pixmap=picture)
    return doc.tobytes()


def test_the_real_ocr_is_stopped_then_read_to_its_end(browser, tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(_scan(6))
    with W._window(browser, tmp_path, pdf) as (_proc, page):
        page.evaluate("void EditorOcr.recognise()")
        expect(page.locator("#e84-progress")).to_contain_text("1 page sur 6", timeout=60000)
        page.locator("#e84-stop").click()
        expect(page.locator(".message.info").last).to_have_text(
            "Reconnaissance du texte annulée. Aucun texte n'a été ajouté.", timeout=5000)
        expect(page.locator("#e84-stop")).to_be_hidden()
        assert page.evaluate("Editor.refresh().then(() => Editor.state.doc.modified)") is False
        # the reader is ready for the next one
        assert page.evaluate("EditorOcr.recognise()") is True
        assert page.evaluate("Editor.state.doc.modified") is True


def test_a_redaction_and_what_it_leaves_go_from_the_saved_file(browser, tmp_path, ui):
    pdf = tmp_path / "dossier.pdf"
    pdf.write_bytes(_telling())
    assert e06_pdfs.file_holders(pdf.read_bytes(), SECRET)
    with pymupdf.open(pdf) as doc:
        rect = list(doc[0].search_for(SECRET)[0])
    with W._window(browser, tmp_path, pdf) as (_proc, page):
        said = []
        page.on("dialog", lambda d: (said.append(d.message), d.accept()))
        page.evaluate("""(rect) => Editor.api('/api/structure/marks/add', { json: { marks: [{ page: 0, rects: [rect] }],
          revision: Editor.state.doc.revision } }).then(() => Editor.refresh())""", rect)
        ui.open_task(page, "Structure")
        page.get_by_role("button", name="Tout appliquer").click()
        expect(page.locator(".message.success").last).to_have_text(
            "Métadonnées, signets et pièces jointes retirés.", timeout=20000)
        assert len(said) == 2 and "2 signets et 1 pièce jointe" in said[1]
        page.keyboard.press("Control+s")
        expect(page.locator("#doc-modified")).to_be_hidden(timeout=20000)
    assert e06_pdfs.file_holders(pdf.read_bytes(), SECRET) == []
