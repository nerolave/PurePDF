"""« Partager », « Ouvrir dans Word » and « PDF vers Word » (2026-12-23): the conversion says its step,
its page and its part, stops at once, and the document closes afterwards. The real conversion runs."""

from __future__ import annotations

import os
import re
import time

import pytest
from playwright.sync_api import expect

import test_e86_partager as share
from fixtures import e02_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e86_partager import hands  # noqa: F401 - autouse
from test_fix_word_a_part import _form

STEP = re.compile(r"^Étape [1-4] sur 4\u00a0: .+, page \d+ sur 30 \(\d+\u00a0%\)$")
SHOTS = os.environ.get("EDITOR_SHOTS")


@pytest.fixture
def long_form(page, tmp_path):
    path = tmp_path / "Formulaire long.pdf"
    path.write_bytes(_form(30, 18))
    page.evaluate("p => Editor._openPath(p)", str(path))
    expect(page.locator("#doc-name")).to_have_text(path.name)
    return path


def test_the_share_with_word_says_its_step_and_stops_at_once(page, long_form, hands):  # noqa: F811
    share._menu(page)
    page.locator("#share-word").click()
    box = page.get_by_role("dialog", name="Préparation du fichier")
    expect(box).to_be_visible(timeout=10000)
    expect(box.get_by_role("status")).to_have_text(STEP, timeout=15000)
    assert 0 <= box.locator("progress").evaluate("(b) => b.value") <= 1
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "partage-word.png"))
    asked = time.monotonic()
    box.get_by_role("button", name="Annuler").click()
    expect(box).to_be_hidden(timeout=5000)
    assert time.monotonic() - asked < 3
    expect(page.locator("#messages .message").last).to_have_text("Partage annulé.")
    assert hands == []
    assert page.evaluate("Editor.askClose(true)") is not False
    expect(page.locator("#close-dialog")).to_be_hidden()


def test_pdf_to_word_says_its_step_leaves_the_page_free_and_stops(page, long_form, tmp_path, ui):
    ui.command(page, "PDF vers Word").click()
    page.locator("#pages-word-dialog button[value=ok]").click()
    out = tmp_path / "long.docx"
    f.answer_path(page, out)
    status = page.locator(".pages-busy")
    expect(status).to_have_text(re.compile(r"^Conversion en Word en cours\. Étape [1-4] sur 4\u00a0: "), timeout=15000)
    page.locator("#thumbnails .thumb").nth(3).click()
    page.wait_for_function("Editor.state.page === 3", timeout=5000)
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "pdf-vers-word.png"))
    page.get_by_role("button", name="Arrêter la conversion").click()
    f.wait_message(page, "info", "Conversion arrêtée\u00a0: aucun fichier n'a été écrit.")
    expect(status).to_be_hidden()
    expect(page.get_by_role("button", name="Arrêter la conversion")).to_be_hidden()
    assert not out.exists()
