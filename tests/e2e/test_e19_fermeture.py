"""Step 19, point 15: closing the real window with a change not saved asks a question.

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop. Model:
tests/e2e/test_e01_fenetre_reelle.py (CDP on the WebView2 debugging port, ``python -P -m
app`` with PYTHONPATH on the copy under test, a temporary current folder). The window is
closed by WM_CLOSE, as its close button does; the question is the dialog of the page
(« Enregistrer », « Ne pas enregistrer », « Annuler »). The document has a file, so
« Enregistrer » writes it without the native dialog of Windows (which would block
Playwright).
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import stat
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect

from fixtures import e03_pdfs

ROOT = Path(__file__).resolve().parents[2]
DIALOG = "#close-dialog"

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _close_windows_of(pid: int) -> int:
    """Send WM_CLOSE to the visible top level windows of the process and its children."""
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


@contextlib.contextmanager
def _window(browser, tmp_path, pdf: Path):
    port = _free_port()
    env = dict(os.environ, EDITOR_CDP_PORT=str(port), EDITOR_CDP_USER_DATA=str(tmp_path / "wv2"),
               PYTHONPATH=str(ROOT))
    run_dir = tmp_path / "cwd"
    run_dir.mkdir(exist_ok=True)
    proc = subprocess.Popen([sys.executable, "-P", "-m", "app", str(pdf)], cwd=run_dir, env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    window = None
    try:
        deadline = time.monotonic() + 60
        targets = []
        while time.monotonic() < deadline and not targets:
            assert proc.poll() is None, "the application stopped"
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as r:
                    targets = [t for t in json.load(r) if t.get("url", "").startswith("http://127.0.0.1:")]
            except OSError:
                targets = []
            if not targets:
                time.sleep(0.5)
        assert targets, "no page of the editor on the debugging port"
        window = browser.browser_type.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=20000)
        # the page of the window may reach the connection a moment after it (a loaded machine,
        # the whole suite): it is waited for, within a bound, by the events of the connection
        page = None
        deadline = time.monotonic() + 30
        while page is None:
            found = [p for c in window.contexts for p in c.pages if p.url.startswith("http://127.0.0.1:")]
            if found:
                page = found[0]
                break
            assert time.monotonic() < deadline, "the page of the editor is not in the window"
            assert proc.poll() is None, "the application stopped"
            if window.contexts:
                with contextlib.suppress(PlaywrightTimeoutError):
                    window.contexts[0].wait_for_event("page", timeout=1000)
            else:
                window.close()
                time.sleep(0.5)
                window = browser.browser_type.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=20000)
        expect(page.locator("#doc-name")).to_have_text(pdf.name, timeout=20000)
        yield proc, page
    finally:
        if window is not None:
            with contextlib.suppress(Exception):
                window.close()
        import psutil

        if proc.poll() is None:
            family = [psutil.Process(proc.pid), *psutil.Process(proc.pid).children(recursive=True)]
            for member in family:
                with contextlib.suppress(psutil.NoSuchProcess):
                    member.terminate()
            psutil.wait_procs(family, timeout=15)


def _change(page, text):
    page.evaluate("(b) => Editor.api('/api/textlayer/add', {json: b}).then(() => Editor.refresh())",
                  {"page": 0, "x": 120, "y": 220, "text": text, "font": "helv", "size": 20,
                   "color": "#c81e1e"})
    expect(page.locator("#doc-modified")).to_be_visible()


def _ask(proc, page):
    assert _close_windows_of(proc.pid) >= 1
    expect(page.locator(DIALOG)).to_be_visible(timeout=15000)


def _still_open(proc, page):
    expect(page.locator(DIALOG)).to_be_hidden()
    time.sleep(1)  # a close that was not cancelled would end the process within this second
    assert proc.poll() is None
    assert page.evaluate("Editor.state.doc.modified") is True


def _pdf(tmp_path, name) -> Path:
    path = tmp_path / name
    path.write_bytes(e03_pdfs.pages_pdf())
    return path


def test_cancel_escape_failed_save_keep_the_window_then_save_closes(browser, tmp_path):
    pdf = _pdf(tmp_path, "fermer-enregistrer.pdf")
    original = pdf.read_bytes()
    captures = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    captures.mkdir(parents=True, exist_ok=True)
    with _window(browser, tmp_path, pdf) as (proc, page):
        _change(page, "Avant fermeture")
        _ask(proc, page)
        dialog = page.locator(DIALOG)
        expect(dialog.get_by_role("heading")).to_have_text("Fermer PurePDF")
        expect(dialog).to_contain_text("« fermer-enregistrer.pdf » a des modifications non enregistrées")
        for name in ("Enregistrer", "Ne pas enregistrer", "Annuler"):
            expect(dialog.get_by_role("button", name=name, exact=True)).to_be_visible()
        page.screenshot(path=str(captures / "e19-question-fermeture.png"))
        dialog.get_by_role("button", name="Annuler", exact=True).click()
        _still_open(proc, page)
        _ask(proc, page)
        page.keyboard.press("Escape")
        _still_open(proc, page)
        # a save that fails (read-only file) keeps the window open and the document intact
        os.chmod(pdf, stat.S_IREAD)
        try:
            _ask(proc, page)
            dialog.get_by_role("button", name="Enregistrer", exact=True).click()
            expect(page.locator(".message.error").last).to_be_visible(timeout=15000)
            _still_open(proc, page)
        finally:
            os.chmod(pdf, stat.S_IREAD | stat.S_IWRITE)
        assert pdf.read_bytes() == original
        _ask(proc, page)
        dialog.get_by_role("button", name="Enregistrer", exact=True).click()
        assert proc.wait(timeout=30) == 0
    assert "Avant fermeture" in pymupdf.open(pdf)[0].get_text()


def test_do_not_save_closes_and_writes_nothing(browser, tmp_path):
    pdf = _pdf(tmp_path, "fermer-sans.pdf")
    original = pdf.read_bytes()
    with _window(browser, tmp_path, pdf) as (proc, page):
        _change(page, "Jamais écrit")
        _ask(proc, page)
        page.locator(DIALOG).get_by_role("button", name="Ne pas enregistrer", exact=True).click()
        assert proc.wait(timeout=30) == 0
    assert pdf.read_bytes() == original


def test_no_change_closes_without_question(browser, tmp_path):
    pdf = _pdf(tmp_path, "fermer-intact.pdf")
    with _window(browser, tmp_path, pdf) as (proc, page):
        assert _close_windows_of(proc.pid) >= 1
        assert proc.wait(timeout=30) == 0
