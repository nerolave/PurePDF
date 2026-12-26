"""The window « Imprimer » in the real window of PurePDF, with the real driver of « Microsoft Print
to PDF »: the server started by the window, its child that talks to Windows, the file written.

Skipped unless EDITOR_TEST_REAL_WINDOW=1. Only the name of the file is given by the test, in the place
of the native window that asks for it. No sheet of paper: that printer alone is shown.
"""

from __future__ import annotations

import ctypes
import os
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures.e08_fenetre import real_window

NAME = "Microsoft Print to PDF"

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _default_printer() -> str:
    size = ctypes.c_ulong(0)
    spool = ctypes.WinDLL("winspool.drv")
    spool.GetDefaultPrinterW(None, ctypes.byref(size))
    name = ctypes.create_unicode_buffer(max(1, size.value))
    return name.value if spool.GetDefaultPrinterW(name, ctypes.byref(size)) else ""


@pytest.fixture
def default_printer_kept():
    """Windows makes the last printer used the default one: put back the one found.

    Run from the shell of a packaged application (the desktop application of Claude), the change stays in
    the private registry of that application: the printer is then to be put back from a plain terminal.
    """
    found = _default_printer()
    yield
    if found and _default_printer() != found:
        assert ctypes.WinDLL("winspool.drv").SetDefaultPrinterW(found), f"{found} is no longer the default printer"
        assert _default_printer() == found


def test_ctrl_p_prints_to_a_file_from_the_real_window(browser, tmp_path, monkeypatch, default_printer_kept):
    monkeypatch.setenv("EDITEUR_PDF_IMPRIMANTES", NAME)
    source, target = tmp_path / "source.pdf", tmp_path / "imprimé.pdf"
    doc = pymupdf.open()
    for n in range(3):
        doc.new_page(width=595, height=842).insert_text((72, 100), f"Feuille {n + 1}", fontsize=40)
    doc.save(source)
    before = Path(source).read_bytes()
    ctypes.windll.user32.SetCursorPos(5, 5)      # the real mouse, out of what is clicked
    with real_window(source, tmp_path, browser.browser_type) as page:
        page.keyboard.press("Control+p")
        dialog = page.locator("#print-dialog")
        expect(page.locator("#pr-sheet")).to_be_visible(timeout=20000)
        expect(page.locator("#pr-printer")).to_have_value(NAME)
        page.get_by_role("button", name="Livret").click()
        expect(page.locator("#pr-where")).to_contain_text("Feuille 1 sur")
        page.get_by_role("button", name="Taille", exact=True).click()
        expect(page.locator("#pr-where")).to_contain_text("Feuille 1 sur 3")
        page.evaluate("(path) => { Editor.pickSavePath = async () => path; }", str(target))
        page.locator("#pr-ok").click()
        expect(dialog).to_be_hidden(timeout=60000)
        assert target.exists(), "said printed before the file is there"
    with pymupdf.open(target) as printed:
        assert printed.page_count == 3
    assert Path(source).read_bytes() == before
    assert not list(tmp_path.glob(".~*"))
