"""Driving the real pywebview window by CDP (WebView2 debugging port).

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop.
No native dialog is opened here, since one would block Playwright.

The Playwright of the session (``browser`` fixture of tests/conftest.py) connects over CDP:
a second sync_playwright() failed ("Sync API inside the asyncio loop") as soon as a
Chromium test ran before in the same run. The application starts by ``python -P -m app``
with PYTHONPATH on the copy under test and a temporary current folder (step 08 rule):
a process holding the folder of a worktree blocks its closing.
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect

from fixtures import e01_pdfs

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _close_windows_of(pid: int) -> int:
    """Send WM_CLOSE to the visible top level windows of a process, as its close button does.

    The python.exe of a venv is a launcher: the window belongs to its child process.
    """
    import ctypes
    from ctypes import wintypes

    import psutil

    pids = {pid, *(child.pid for child in psutil.Process(pid).children(recursive=True))}

    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in pids and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    for hwnd in found:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    return len(found)


def test_real_window_shows_the_document(browser, tmp_path):
    pdf = tmp_path / "fenetre.pdf"
    pdf.write_bytes(e01_pdfs.multi_page_pdf())
    port = _free_port()
    env = dict(os.environ, EDITOR_CDP_PORT=str(port), EDITOR_CDP_USER_DATA=str(tmp_path / "wv2"),
               PYTHONPATH=str(ROOT))
    run_dir = tmp_path / "cwd"
    run_dir.mkdir()
    creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen([sys.executable, "-P", "-m", "app", str(pdf)], cwd=run_dir, env=env,
                            creationflags=creation)
    try:
        # Wait for the page target of the window on the debugging port before
        # connecting (the sync API of Playwright handles no event while sleeping).
        deadline = time.monotonic() + 60
        targets = []
        while time.monotonic() < deadline:
            assert proc.poll() is None, "the application stopped"
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as r:
                    targets = [t for t in json.load(r) if t.get("url", "").startswith("http://127.0.0.1:")]
            except OSError:
                targets = []
            if targets:
                break
            time.sleep(0.5)
        assert targets, "no page of the editor on the debugging port"
        window = browser.browser_type.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=20000)
        try:
            # the page target may be attached a moment after the connection, under the load of
            # the whole run: wait for it (a Playwright call lets the sync API handle its events)
            pages = []
            page_deadline = time.monotonic() + 20
            while True:
                pages = [p for c in window.contexts for p in c.pages if p.url.startswith("http://127.0.0.1:")]
                if pages or time.monotonic() > page_deadline:
                    break
                if window.contexts:
                    with contextlib.suppress(Exception):
                        window.contexts[0].wait_for_event("page", timeout=500)
                else:
                    time.sleep(0.5)
            assert pages, "the page of the editor is not in the window"
            page = pages[0]
            page_url = page.url.split("#")[0]
            expect(page.locator("#doc-name")).to_have_text("fenetre.pdf", timeout=20000)
            expect(page.locator("#doc-pages")).to_have_text("3 pages")
            expect(page.locator(".thumb")).to_have_count(3)
            assert page.evaluate("!!(window.pywebview && window.pywebview.api)")
        finally:
            window.close()
        # Closing the window (no change to save) stops the server and the process.
        assert _close_windows_of(proc.pid) >= 1
        assert proc.wait(timeout=30) == 0
        with pytest.raises(OSError):
            urllib.request.urlopen(page_url, timeout=2)
    finally:
        # Only the process started here and its children (the venv launcher spawns one).
        import psutil

        if proc.poll() is None:
            family = [psutil.Process(proc.pid), *psutil.Process(proc.pid).children(recursive=True)]
            for member in family:
                with contextlib.suppress(psutil.NoSuchProcess):
                    member.terminate()
            psutil.wait_procs(family, timeout=15)
