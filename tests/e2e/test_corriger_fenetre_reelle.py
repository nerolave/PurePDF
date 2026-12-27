"""« Corriger » of the presentation in the real pywebview window: a paragraph corrected full screen, taken back,
given up, then kept and saved in the file.

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (model: tests/e2e/test_e81_fenetre_reelle.py).
"""

from __future__ import annotations

import os

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
from test_corriger_presentation import A, B, TOOL, UNTOUCHED, add, body, open_at, paragraphs_pdf, zone
from test_e67_fenetre_reelle import _close, _main, _rect
from test_e81_fenetre_reelle import OFF, ON, _ready
from test_fix_plein_ecran_f11 import _screen_of, _until
from test_remplir_presentation import until

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def test_a_paragraph_is_corrected_full_screen_taken_back_then_saved(browser, tmp_path, _preferences_file):
    pdf = tmp_path / "a-corriger.pdf"
    pdf.write_bytes(paragraphs_pdf())
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        before, screen = _rect(hwnd), _screen_of(hwnd)
        _ready(page)
        page.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("F5")
        page.wait_for_function(ON)
        assert _until(lambda: _rect(hwnd) == screen), "precondition: F5 did not put the window full screen"
        page.keyboard.press("t")
        page.wait_for_function(TOOL + " === 'correct'")

        open_at(page, A)
        add(page, " Un.")
        page.keyboard.press("Control+Enter")
        until(page, lambda p: "confirmer. Un." in body(p), True, "the correction written")
        page.keyboard.press("Control+z")
        until(page, lambda p: body(p), UNTOUCHED, "the correction taken back")

        open_at(page, B)
        add(page, " Laisse.")
        page.keyboard.press("Escape")
        expect(zone(page)).to_have_count(0)
        assert body(page) == UNTOUCHED and page.evaluate(ON), "Échap gave up the text, and only it"

        open_at(page, B)
        add(page, " Garde.")
        page.keyboard.press("Control+Enter")
        until(page, lambda p: "nombreux. Garde." in body(p), True, "the correction kept")
        page.keyboard.press("Escape")   # « Présenter »
        page.keyboard.press("Escape")
        page.wait_for_function(OFF)
        assert _until(lambda: _rect(hwnd) == before), "the window did not come back"
        page.keyboard.press("Control+s")

        def saved() -> bool:
            with pymupdf.open(pdf) as doc:
                return "Garde." in doc[0].get_text()
        assert _until(saved), "the correction is not in the file saved"
        _close(proc)
