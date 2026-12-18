"""Step 33, recipe points 5, 9 and T2 in the real pywebview window (WebView2).

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop (model:
tests/e2e/test_e19_fermeture.py, CDP on the debugging port of WebView2). The gesture goes by CDP
(mouse and keys of Playwright) to the page of the window; the clipboard is read in Windows itself
(OpenClipboard, CF_UNICODETEXT, « HTML Format », « PNG »), what any other application pastes. The
clipboard is emptied by Windows before each copy, so that an old content never passes for a copy.
« Enregistrer… » is not driven here: the dialog of Windows it opens would block the test.
"""

from __future__ import annotations

import ctypes
import os
import re
import time
from ctypes import wintypes

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
from fixtures import e33_pdfs as F

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

CF_UNICODETEXT = 13

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalSize.argtypes = [ctypes.c_void_p]


def _open_clipboard() -> None:
    for _ in range(50):  # another program (the writer itself) may hold it a moment
        if user32.OpenClipboard(None):
            return
        time.sleep(0.05)
    raise AssertionError("the clipboard of Windows stays held by another program")


def _empty_clipboard() -> None:
    _open_clipboard()
    try:
        user32.EmptyClipboard()
    finally:
        user32.CloseClipboard()


def _data(fmt: int) -> bytes | None:
    if not user32.IsClipboardFormatAvailable(fmt):
        return None
    handle = user32.GetClipboardData(fmt)
    if not handle:
        return None
    pointer = kernel32.GlobalLock(handle)
    try:
        return ctypes.string_at(pointer, kernel32.GlobalSize(handle))
    finally:
        kernel32.GlobalUnlock(handle)


def _windows_clipboard() -> dict:
    """The text, the HTML fragment and the PNG of the clipboard of Windows (those that are there)."""
    _open_clipboard()
    try:
        out = {}
        text = _data(CF_UNICODETEXT)
        if text is not None:
            out["text"] = text.decode("utf-16-le").split("\x00", 1)[0].replace("\r\n", "\n")
        html = _data(user32.RegisterClipboardFormatW("HTML Format"))
        if html is not None:
            out["html"] = html.split(b"\x00", 1)[0].decode("utf-8")
        png = _data(user32.RegisterClipboardFormatW("PNG"))
        if png is not None:
            out["png"] = png
        return out
    finally:
        user32.CloseClipboard()


def _wait_clipboard(key: str, timeout: float = 15.0) -> dict:
    end = time.monotonic() + timeout
    while True:
        got = _windows_clipboard()
        if got.get(key):
            return got
        assert time.monotonic() < end, f"the clipboard of Windows holds no {key}: {sorted(got)}"
        time.sleep(0.2)


def _pdf(tmp_path, data: bytes, name: str):
    path = tmp_path / name
    path.write_bytes(data)
    return path


def _ready(page) -> None:
    F.wait_layer(page, 0)
    page.bring_to_front()
    page.locator("#viewer").click(position={"x": 5, "y": 5})  # the page has the focus


def test_ctrl_c_in_the_real_window_puts_the_words_in_the_clipboard_of_windows(browser, tmp_path):
    """Point 5: a drag over two lines, then Ctrl+C, gives the text of the two lines to Windows."""
    with W._window(browser, tmp_path, _pdf(tmp_path, F.fonts_pdf(), "polices.pdf")) as (proc, page):
        _ready(page)
        words = F.words(page)
        _empty_clipboard()
        F.drag_select(page, words.filter(has_text="Facture").first, words.filter(has_text="Times").first)
        page.keyboard.press("Control+c")
        assert _wait_clipboard("text")["text"] == "Facture numéro 2026 réglée\nÉcrit en Times"


def test_copier_l_image_in_the_real_window_puts_a_png_in_the_clipboard_of_windows(browser, tmp_path):
    """Point 9: « Copier l'image » gives Windows the image at its own resolution, as PNG."""
    with W._window(browser, tmp_path, _pdf(tmp_path, F.images_pdf(), "photos.pdf")) as (proc, page):
        _ready(page)
        _empty_clipboard()
        F.right_click(page, 0, 150, 160)
        F.menu(page).get_by_role("menuitem", name="Copier l'image").click()
        png = _wait_clipboard("png")["png"]
        pix = pymupdf.Pixmap(png)
        assert (pix.width, pix.height) == F.IMAGES["jpeg"]


def test_copier_le_tableau_in_the_real_window_gives_windows_text_and_html(browser, tmp_path):
    """T2: « Copier le tableau » gives Windows a text with tabulations and an HTML table."""
    with W._window(browser, tmp_path, _pdf(tmp_path, F.table_pdf("lined"), "tableau.pdf")) as (proc, page):
        _ready(page)
        _empty_clipboard()
        F.right_click(page, 0, 120, 111)
        F.menu(page).get_by_role("menuitem", name="Copier le tableau").click()
        got = _wait_clipboard("html")
        assert got["text"].strip("\n") == "\n".join("\t".join(row) for row in F.LINED)
        cells = re.findall(r"<td[^>]*>(.*?)</td>", got["html"], flags=re.S)
        assert cells == [c for row in F.LINED for c in row]
