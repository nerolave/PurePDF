"""Step 74, B22 with the save dialog of Windows itself: a name typed without its extension.

Skipped unless EDITOR_TEST_REAL_WINDOW=1. « bilan » is typed while bilan.xlsx (or .csv) exists: Windows
must complete the name and ask before it is replaced. The dialog is driven by messages to its own
controls (no key, no mouse), so it needs neither the foreground nor the clipboard.
"""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

import psutil
import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
import test_e33_fenetre_reelle as E33
from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

WM_SETTEXT, WM_COMMAND, BM_CLICK = 0x000C, 0x0111, 0x00F5
TDM_CLICK_BUTTON = 0x0400 + 102
IDCANCEL, IDNO = 2, 7
CB = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM) if os.name == "nt" else None


def _class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(80)
    ctypes.windll.user32.GetClassNameW(wintypes.HWND(hwnd), buf, 80)
    return buf.value


def _dialogs(pid: int) -> list[int]:
    family = {pid, *(c.pid for c in psutil.Process(pid).children(recursive=True))}
    found = []

    def see(hwnd, _):
        owner = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
        if owner.value in family and ctypes.windll.user32.IsWindowVisible(wintypes.HWND(hwnd)) and _class(hwnd) == "#32770":
            found.append(hwnd)
        return True

    ctypes.windll.user32.EnumWindows(CB(see), 0)
    return found


def _children(hwnd: int, kind: str) -> list[int]:
    found = []

    def see(child, _):
        if _class(child) == kind and ctypes.windll.user32.IsWindowVisible(wintypes.HWND(child)):
            found.append(child)
        return True

    ctypes.windll.user32.EnumChildWindows(wintypes.HWND(hwnd), CB(see), 0)
    return found


def _wait(what, seconds: float = 20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = what()
        if got:
            return got
        time.sleep(0.2)
    return None


def _post(hwnd: int, message: int, value: int = 0) -> None:
    ctypes.windll.user32.PostMessageW(wintypes.HWND(hwnd), message, value, 0)


@pytest.mark.parametrize("entry, ext", [("Enregistrer pour Excel…", ".xlsx"), ("Enregistrer en CSV…", ".csv")])
def test_windows_asks_before_an_existing_file_is_replaced(browser, tmp_path, entry, ext):
    target = tmp_path / ("bilan" + ext)
    target.write_bytes(b"the work of the user")
    with W._window(browser, tmp_path, E33._pdf(tmp_path, F.long_table(1), "stock.pdf")) as (proc, page):
        F33.wait_layer(page, 0)
        tag = page.locator(".tab-tag")
        expect(tag).to_be_visible(timeout=30000)
        tag.click()
        page.locator("#sel-menu").get_by_role("menuitem", name=entry).click()
        found = []
        try:
            found = _wait(lambda: _dialogs(proc.pid))
            assert found, "the save dialog of Windows did not open"
            dialog = found[0]
            edit = _wait(lambda: _children(dialog, "Edit"))[0]
            typed = ctypes.c_wchar_p(str(tmp_path / "bilan"))
            ctypes.windll.user32.SendMessageW(wintypes.HWND(edit), WM_SETTEXT, 0, typed)
            save = ctypes.windll.user32.GetDlgItem(wintypes.HWND(dialog), 1)
            assert save, "precondition: no button to save"
            time.sleep(0.5)
            _post(save, BM_CLICK)
            asked = _wait(lambda: [d for d in _dialogs(proc.pid) if d != dialog], 8)
            assert target.read_bytes() == b"the work of the user", "the file was replaced without a question"
            assert asked, "Windows asked nothing"
        finally:
            for _ in range(20):  # the question, then the dialog
                left = _dialogs(proc.pid)
                if not left:
                    break
                for d in left:  # « Non » to the question, « Annuler » to the dialog
                    if found and d == found[0]:
                        _post(d, WM_COMMAND, IDCANCEL)
                    else:
                        _post(d, TDM_CLICK_BUTTON, IDNO)
                        _post(d, WM_COMMAND, IDNO)
                time.sleep(0.5)
        assert not _dialogs(proc.pid)
        assert target.read_bytes() == b"the work of the user"
