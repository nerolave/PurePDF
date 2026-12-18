"""The real pywebview window (WebView2) driven by CDP, for the step 08 tests and after.

    def test_x(browser, tmp_path):
        with real_window(pdf_path, tmp_path, browser.browser_type) as page:
            ...  # page: the Playwright page of the editor, connected over CDP

Pass the BrowserType of the session ``browser`` fixture (tests/conftest.py): a second
sync_playwright() in the same run fails ("Sync API inside the asyncio loop") as soon
as a Chromium test ran before. Without it, a Playwright of its own is started.

The application is started by ``python -P -m app <pdf>`` with PYTHONPATH on the copy
under test (the folder holding app/, from this file) and a temporary current folder,
never the copy. At the end the document is brought back to its saved state (undo
until nothing is left, so that closing asks nothing), the window gets WM_CLOSE as
its close button sends, and no process of its family may remain.
No native dialog may be opened by a test: it would block Playwright.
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

COPY = Path(__file__).resolve().parents[2]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def family(pid: int) -> list:
    import psutil

    try:
        root = psutil.Process(pid)
        return [root, *root.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []


def close_windows_of(pids: set[int]) -> int:
    """Send WM_CLOSE to the visible top level windows of these processes."""
    import ctypes
    from ctypes import wintypes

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


def _wait_target(proc, port: int, timeout: float = 60) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        assert proc.poll() is None, "the application stopped"
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as r:
                if any(t.get("url", "").startswith("http://127.0.0.1:") for t in json.load(r)):
                    return
        except OSError:
            pass
        time.sleep(0.5)
    raise AssertionError("no page of the editor on the debugging port")


WAIT = 20.0  # seconds: bound of every wait of this helper on the window


def _pause(browser, seconds: float) -> None:
    """Let Playwright take the events of the window for ``seconds``: a page opened or
    navigated meanwhile shows in ``browser.contexts`` only once its events are read,
    which a plain sleep would not do (the sync API reads them inside its own calls)."""
    pages = [p for c in browser.contexts for p in c.pages]
    if pages:
        pages[0].wait_for_timeout(seconds * 1000)
        return
    contexts = browser.contexts
    if contexts:
        with contextlib.suppress(Exception):
            contexts[0].wait_for_event("page", timeout=seconds * 1000)
        return
    time.sleep(seconds)


def editor_page(browser, timeout: float = WAIT, interval: float = 0.25):
    """The page http://127.0.0.1 of the editor once it is in a context of the window.

    The CDP target exists before the page is loaded in it (B06 of step 08): polled,
    bounded by ``timeout`` seconds."""
    deadline = time.monotonic() + timeout
    while True:
        pages = [p for c in browser.contexts for p in c.pages if p.url.startswith("http://127.0.0.1:")]
        if pages:
            return pages[0]
        if time.monotonic() > deadline:
            urls = [p.url for c in browser.contexts for p in c.pages]
            raise AssertionError(f"the page of the editor is not in the window after {timeout:g} s"
                                 f" (pages: {urls})")
        _pause(browser, interval)


def back_to_saved(page) -> None:
    """Undo every operation by the API, so that closing the window asks nothing."""
    for _ in range(200):
        doc = page.evaluate("Editor.api('/api/document')")
        if not doc.get("open") or not doc.get("can_undo"):
            break
        page.evaluate("Editor.api('/api/document/undo', {json: {}, quiet: true})")
    doc = page.evaluate("Editor.api('/api/document')")
    assert not doc.get("modified"), "the document stays modified: closing would open a native dialog"


@contextlib.contextmanager
def real_window(pdf: Path, tmp_path: Path, browser_type=None, ready_pages: int | None = None):
    """Start the window on ``pdf``, yield the Playwright page, close and check no process is left."""
    import psutil
    from playwright.sync_api import expect, sync_playwright

    port = free_port()
    run_dir = tmp_path / "cwd"
    run_dir.mkdir(exist_ok=True)
    env = dict(os.environ, EDITOR_CDP_PORT=str(port), EDITOR_CDP_USER_DATA=str(tmp_path / "wv2"),
               PYTHONPATH=str(COPY))
    creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen([sys.executable, "-P", "-m", "app", str(pdf)], cwd=run_dir, env=env,
                            creationflags=creation)
    seen: dict[int, psutil.Process] = {}
    try:
        _wait_target(proc, port)
        with contextlib.ExitStack() as stack:
            if browser_type is None:
                browser_type = stack.enter_context(sync_playwright()).chromium
            browser = browser_type.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=20000)
            page = editor_page(browser)
            page.set_default_timeout(15000)
            try:
                page.wait_for_function("window.Editor && Editor.ready && Editor.state.doc",
                                       timeout=WAIT * 1000)
            except Exception as exc:
                raise AssertionError(f"the editor shows no document after {WAIT:g} s: {exc}") from exc
            page.evaluate("Editor.ready")
            if ready_pages:
                expect(page.locator(".thumb")).to_have_count(ready_pages, timeout=WAIT * 1000)
            try:
                yield page
            finally:
                for member in family(proc.pid):
                    seen[member.pid] = member
                with contextlib.suppress(Exception):
                    back_to_saved(page)
                browser.close()
        for member in family(proc.pid):
            seen[member.pid] = member
        assert close_windows_of(set(seen)) >= 1, "no window of the application to close"
        assert proc.wait(timeout=30) == 0
    finally:
        for member in family(proc.pid):
            seen[member.pid] = member
        if proc.poll() is None:
            for member in seen.values():
                with contextlib.suppress(psutil.NoSuchProcess):
                    member.terminate()
        _gone, alive = psutil.wait_procs(list(seen.values()), timeout=20)
        for member in alive:
            with contextlib.suppress(psutil.NoSuchProcess):
                member.kill()
        assert not alive, f"processes of the application left after the test: {[m.pid for m in alive]}"
