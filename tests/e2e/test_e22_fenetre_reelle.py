"""Step 22, recipe points 4 and 5 in the real pywebview window (WebView2).

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop (model:
tests/e2e/test_e19_fermeture.py). Ctrl+N is sent by CDP (Input.dispatchKeyEvent, what
Playwright sends) in one test, and by the keyboard of Windows (keybd_event to the window brought
to the foreground) in the other, the path a real key press takes through the accelerators of
WebView2. After each, the page shows the blank document, and neither a visible top level window
of the family of the process nor a page of the debugging connection was added. The blank
document, untouched, then closes with the window without any question (point 5).

Measured on 2026-11-18: by CDP, WebView2 opened no second window even with the preventDefault of
core.js removed, so the CDP test proves the page gets the key, not the guard. The keyboard test is
skipped while the session of Windows is locked (no key reaches a window then).
"""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
from fixtures.e08_fenetre import family

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

VK_CONTROL, VK_MENU, VK_N = 0x11, 0x12, 0x4E
KEYUP = 0x0002


def _windows(pid: int) -> list[int]:
    """The visible top level windows of the process and of its children (WebView2 included)."""
    user32 = ctypes.windll.user32
    pids = {m.pid for m in family(pid)}
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in pids and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    return sorted(found)


def _area(hwnd: int) -> int:
    rect = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return (rect.right - rect.left) * (rect.bottom - rect.top)


def _title(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetWindowTextW(hwnd, buffer, 256)
    return buffer.value


def _pages(page) -> int:
    page.wait_for_timeout(1500)  # a window opened meanwhile reaches the connection by its events
    return sum(len(c.pages) for c in page.context.browser.contexts)


def _to_front(hwnd: int) -> bool:
    """Bring the window to the foreground: the input of this thread joined to that of the window in
    front lifts the foreground lock of Windows.

    No Alt press (step 24, 2026-11-19): with another application of an open session in front, an Alt
    tapped before the switch left the page deaf to the debugging port (Locator.click and evaluate
    waited for ever); joined input alone brought the window in front in every probe."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    for _ in range(10):
        # the input of this thread joined to that of the window in front, which may give the focus
        front = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
        mine = kernel32.GetCurrentThreadId()
        joined = front and front != mine and user32.AttachThreadInput(mine, front, True)
        try:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if joined:
                user32.AttachThreadInput(mine, front, False)
        time.sleep(0.3)
        if user32.GetForegroundWindow() == hwnd:
            return True
    return False


def _windows_ctrl_n() -> None:
    user32 = ctypes.windll.user32
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(VK_N, 0, 0, 0)
    user32.keybd_event(VK_N, 0, KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYUP, 0)


def _locked() -> bool:
    """The session shows the lock screen of Windows (LockApp holds the foreground): no key of the
    keyboard reaches a window then."""
    import psutil

    owner = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.windll.user32.GetForegroundWindow(),
                                                  ctypes.byref(owner))
    try:
        return psutil.Process(owner.value).name().lower() == "lockapp.exe"
    except psutil.Error:
        return False


def _park_cursor(hwnd: int) -> None:
    """Step 34: the cursor of Windows (which CDP never moves) put just outside the window. The new
    tab of the blank page is drawn under it, and WebView2 shows the tooltip of what lies under the
    cursor in a window of its own (Chrome_WidgetWin_1, 117 x 25 px, 10 px from the cursor, measured
    2026-11-25): no second window of the application, but a visible window of its family."""
    rect = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
    ctypes.windll.user32.SetCursorPos(max(rect.left - 20, 0), max(rect.top - 20, 0))


def _blank_tab(page):
    """Step 34: with a document open, Ctrl+N opens the blank page in a new tab of the same window,
    an iframe of the page served by its own engine; the frame of that tab once it shows it."""
    deadline = time.monotonic() + 15
    while True:
        tabs = page.evaluate("Editor.tabs ? Editor.tabs.list() : []")
        active = [t for t in tabs if t["active"] and t["port"]]
        if len(tabs) == 2 and active:
            for frame in page.frames:
                if frame.url.startswith(f"http://127.0.0.1:{active[0]['port']}/"):
                    return frame
        assert time.monotonic() < deadline, f"no new tab for the blank page: {tabs}"
        page.wait_for_timeout(100)


def test_ctrl_n_by_cdp_in_the_real_window_opens_the_blank_page_and_no_second_window(browser, tmp_path):
    pdf = W._pdf(tmp_path, "remplace.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        windows = _windows(proc.pid)
        assert windows, "no window of the application"
        pages = _pages(page)
        _park_cursor(max(windows, key=_area))
        page.locator("#viewer").click(position={"x": 20, "y": 20})
        page.keyboard.press("Control+n")
        expect(_blank_tab(page).locator("#doc-name")).to_have_text("Sans titre.pdf")
        assert page.evaluate("Editor.state.doc.name") == "remplace.pdf"
        assert _pages(page) == pages
        assert _windows(proc.pid) == windows
        # untouched, the blank document closes with the window without a question
        assert W._close_windows_of(proc.pid) >= 1
        assert proc.wait(timeout=30) == 0


def test_ctrl_n_by_the_keyboard_of_windows_opens_no_second_window(browser, tmp_path):
    """The key press of a user: through the message loop of the window and the accelerators of
    WebView2 (CDP goes straight to the page, which a missing preventDefault does not show)."""
    if _locked():
        pytest.skip("the session of Windows is locked: no key of the keyboard reaches a window")
    pdf = W._pdf(tmp_path, "remplace.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        windows = _windows(proc.pid)
        assert windows, "no window of the application"
        pages = _pages(page)
        main = max(windows, key=_area)
        assert _to_front(main), (f"the window {_title(main)!r} could not be brought to the foreground,"
                                 f" held by {_title(ctypes.windll.user32.GetForegroundWindow())!r}")
        _park_cursor(main)
        page.locator("#viewer").click(position={"x": 20, "y": 20})
        _windows_ctrl_n()
        blank = _blank_tab(page)
        expect(blank.locator("#doc-name")).to_have_text("Sans titre.pdf", timeout=10000)
        assert _pages(page) == pages
        assert _windows(proc.pid) == windows
        assert blank.evaluate("Editor.state.doc.modified") is False
        # untouched, the blank document closes with the window without a question
        assert W._close_windows_of(proc.pid) >= 1
        assert proc.wait(timeout=30) == 0
