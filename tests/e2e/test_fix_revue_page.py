"""Fix revue-securite (2026-12-27), the page: « Annuler » on the strip of a reading, and the question
about what a redaction leaves outside the pages. The engine is in tests/test_fix_revue_moteur.py."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import document, structure
from fixtures import e41_pdfs as F
from test_e06_panneau_structure import answer_dialogs, panel
from test_fix_ocr_progression_page import slow_ocr  # noqa: F401
from test_fix_revue_moteur import SECRET, _telling

STOP = "#e84-stop"
STRIP = "#e84-progress"
RECOGNISE = "Reconnaissance Textuelle du document (OCR)"


@pytest.mark.parametrize("width", [1280, 640])
def test_a_reading_is_stopped_from_its_strip(slow_ocr, make_page, server, ui, width):  # noqa: F811
    page = make_page(server)
    ui.open_bytes(page, "scan.pdf", F.scan_pdf(6, size=(300, 424)))
    ui.wait_open(page, "scan.pdf", 6)
    button = ui.command(page, RECOGNISE)
    expect(button).to_be_enabled()
    revision = page.evaluate("Editor.state.doc.revision")
    button.click()
    stop = page.locator(STOP)
    expect(stop).to_be_visible()
    page.set_viewport_size({"width": width, "height": 720})
    expect(page.locator(STRIP)).to_contain_text("1 page sur 6", timeout=10000)
    # the text of the strip never runs under the button
    apart = page.evaluate("""([strip, stop]) => {
      const bar = document.querySelector(strip), range = document.createRange(); range.selectNodeContents(bar);
      const at = document.querySelector(stop).getBoundingClientRect(), box = bar.getBoundingClientRect();
      const text = range.getBoundingClientRect();
      return { gap: Math.max(at.left - text.right, at.top - text.bottom), over: at.bottom - box.bottom, side: at.right - box.right }; }""",
                          [STRIP, STOP])
    assert apart["gap"] >= 0 and apart["over"] <= 0 and apart["side"] <= 0, apart
    stop.click()
    expect(page.locator(".message.info").last).to_have_text(
        "Reconnaissance du texte annulée. Aucun texte n'a été ajouté.", timeout=10000)
    expect(stop).to_be_hidden()
    expect(page.locator(STRIP)).to_be_hidden()
    assert page.evaluate("Editor.state.doc.revision") == revision
    assert not document.info()["modified"]
    assert page.evaluate("window.EditorOcr.reading()") is False


def test_a_conversion_shows_no_button_of_the_reading(page, ui):
    ui.open_bytes(page, "scan.pdf", F.scan_pdf(1, size=(300, 424)))
    ui.wait_open(page, "scan.pdf", 1)
    page.evaluate("EditorOcr.showProgress('Conversion du texte', 1, 3)")
    expect(page.locator(STRIP)).to_be_visible()
    expect(page.locator(STOP)).to_be_hidden()


def _open_marked(page, ui) -> None:
    ui.open_bytes(page, "dossier.pdf", _telling())
    ui.wait_open(page, "dossier.pdf", 1)
    with document.locked() as doc:
        rect = doc[0].search_for(SECRET)[0]
    structure.add_marks([{"page": 0, "rects": [list(rect)]}], document.info()["revision"])
    page.evaluate("Editor.refresh()")
    ui.open_task(page, "Structure")


def test_what_a_redaction_leaves_is_named_and_removed(page, ui):
    _open_marked(page, ui)
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(page.locator(".message.success").last).to_have_text("Métadonnées, signets et pièces jointes retirés.")
    assert len(seen) == 2
    assert "des métadonnées (titre, auteur…), 2 signets et 1 pièce jointe" in seen[1]
    left = structure.leftovers()
    assert not (left["pending"] or left["metadata"] or left["bookmarks"] or left["attachments"])


def test_a_refusal_keeps_them_and_says_it(page, ui):
    _open_marked(page, ui)
    answers = iter([True, False])
    page.on("dialog", lambda d: d.accept() if next(answers) else d.dismiss())
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(page.locator(".message.warning").last).to_contain_text("2 signets et 1 pièce jointe")
    expect(page.locator(".message.success").last).to_have_text("Caviardages appliqués.")
    left = structure.leftovers()
    assert left["metadata"] and left["bookmarks"] == 2 and left["attachments"] == 1
