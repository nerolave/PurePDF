"""Step 84, validation: a field moved by the arrows just before the reading goes back to its place.

« Préparer » writes a move 0.7 s after the last arrow, or at once when another gesture leaves
(Editor.watchCalls of formprep.js). The call of the reading asks for that write, which the reading
itself then refuses (« attendez sa fin »): the move, made before the reading, is dropped.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e29_b02_reponse_tardive_garde_le_choix as prepare
import test_e84_avancement as base
from fixtures import e41_pdfs as F
from test_e84_avancement import slow_ocr  # noqa: F401


def test_a_move_made_before_the_reading_is_written(monkeypatch, slow_ocr, make_page, server, ui):  # noqa: F811
    monkeypatch.setattr(base, "STEP", 0.5)
    page = make_page(server)
    ui.open_bytes(page, "scan.pdf", F.scan_pdf(2))
    ui.wait_open(page, "scan.pdf", 2)
    ui.open_task(page, "Formulaire")
    page.locator(prepare.MODE).get_by_role("button", name="Préparer", exact=True).click()
    prepare._create(page, "Texte", 100, 500)
    prepare._click_box(page, "Texte1")
    left = prepare._fields(page)[0]["rect"][0]
    for _ in range(5):
        page.keyboard.press("ArrowRight")
    page.locator("#e84-proposal").get_by_role("button", name="Reconnaître le texte", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("2 pages reconnues (1, 2).", timeout=20000)
    page.wait_for_timeout(1000)
    moved = prepare._fields(page)[0]["rect"][0] - left
    assert moved == pytest.approx(5, abs=0.5), page.locator("#messages > .message").all_inner_texts()
