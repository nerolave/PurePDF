"""Step 34 with step 33: « Sélectionner » and its copies in a tab other than the first.

Skipped unless EDITOR_TEST_REAL_WINDOW=1: a real pywebview window (WebView2) driven by CDP. The
second document of the window lives in a frame of another engine (another origin): its copies
reach the clipboard of Windows only through the permission the frame is given
(allow="clipboard-read; clipboard-write"). The clipboard is read in Windows itself, what any other
application pastes, emptied before each copy so that an old content never passes for a copy.
"""

from __future__ import annotations

import os

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e33_pdfs as F
from test_e33_fenetre_reelle import _empty_clipboard, _wait_clipboard
from test_e34_onglets import _open, _pdf, _tab
from test_e31_fermer_de_force import e31_window

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _second_tab(page, tmp_path, data: bytes, name: str):
    """The frame of a second tab on the PDF ``data``, shown, its text layer ready, focused."""
    path = tmp_path / name
    path.write_bytes(data)
    _tabs, frame = _open(page, path, 2)
    expect(_tab(page, name)).to_have_attribute("aria-selected", "true")
    F.wait_layer(frame, 0)
    page.bring_to_front()
    frame.locator("#viewer").click(position={"x": 5, "y": 5})  # the page of the frame has the focus
    return frame


def _right_click(page, frame, n: int, x: float, y: float) -> None:
    """A right click at (x, y), in points of the page ``n`` of the frame; waits for its menu."""
    box = frame.locator(f'.page-slot[data-page="{n}"]').bounding_box()  # in the window
    zoom = frame.evaluate("Editor.state.zoom")
    page.mouse.click(box["x"] + x * zoom, box["y"] + y * zoom, button="right")
    expect(F.menu(frame)).to_be_visible()


def test_ctrl_c_in_a_second_tab_puts_the_words_in_the_clipboard_of_windows(browser, tmp_path):
    with e31_window(_pdf(tmp_path / "premier.pdf", 1), tmp_path, browser.browser_type) as (proc, page, _s):
        frame = _second_tab(page, tmp_path, F.fonts_pdf(), "polices.pdf")
        words = F.words(frame)
        _empty_clipboard()
        F.drag_select(page, words.filter(has_text="Facture").first, words.filter(has_text="Times").first)
        page.keyboard.press("Control+c")
        assert _wait_clipboard("text")["text"] == "Facture numéro 2026 réglée\nÉcrit en Times"


def test_copier_l_image_in_a_second_tab_puts_a_png_in_the_clipboard_of_windows(browser, tmp_path):
    with e31_window(_pdf(tmp_path / "premier.pdf", 1), tmp_path, browser.browser_type) as (proc, page, _s):
        frame = _second_tab(page, tmp_path, F.images_pdf(), "photos.pdf")
        _empty_clipboard()
        _right_click(page, frame, 0, 150, 160)
        F.menu(frame).get_by_role("menuitem", name="Copier l'image").click()
        pix = pymupdf.Pixmap(_wait_clipboard("png")["png"])
        assert (pix.width, pix.height) == F.IMAGES["jpeg"]


def test_ctrl_0_with_the_focus_on_the_bar_resets_the_zoom_of_the_tab_shown(browser, tmp_path):
    """Ctrl+0 (step 33) pressed after a click on a tab reaches the document of that tab."""
    with e31_window(_pdf(tmp_path / "premier.pdf", 1), tmp_path, browser.browser_type) as (proc, page, _s):
        first_zoom = page.evaluate("Editor.state.zoom")
        frame = _second_tab(page, tmp_path, F.fonts_pdf(), "polices.pdf")
        frame.evaluate("document.getElementById('btn-zoom-in').click()")
        frame.wait_for_function("Math.abs(Editor.state.zoom - 1) > 1e-6")
        _tab(page, "polices.pdf").click()
        page.keyboard.press("Control+0")
        frame.wait_for_function("Math.abs(Editor.state.zoom - 1) < 1e-6")
        # the first tab kept its own zoom
        assert page.evaluate("Editor.state.zoom") == first_zoom
