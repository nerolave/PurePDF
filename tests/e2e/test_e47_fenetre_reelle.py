"""Step 47 in the real window: the native title, the session reopened in its tabs, two tabs that
write the list together (recettes/47.md, points 6, 7 and 8).

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop (WebView2, driven
by CDP, fixture e31_window of step 31, as tests/e2e/test_e34_onglets.py). The list of recent files
goes to the folder of the test (EDITEUR_PDF_PREFERENCES, set by the autouse fixture and passed to
the window by its environment).
"""

from __future__ import annotations

import contextlib
import json
import os
import time
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from app import __version__
from fixtures.e08_fenetre import family
from test_e31_fermer_de_force import e31_window
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

TITLE = f"PurePDF v{__version__}"
ROTATE = "Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}).then(() => Editor.refresh())"


def _pdf(path: Path, pages: int = 2) -> Path:
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    doc.save(path)
    return path


def _native_titles(proc) -> list[str]:
    """The texts of the visible top level windows of the application (the title bar)."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    pids = {m.pid for m in family(proc.pid)}
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in pids and user32.IsWindowVisible(hwnd):
            size = user32.GetWindowTextLengthW(hwnd)
            text = ctypes.create_unicode_buffer(size + 1)
            user32.GetWindowTextW(hwnd, text, size + 1)
            found.append(text.value)
        return True

    user32.EnumWindows(callback, 0)
    return found


def _wait_title(proc, expected: str, timeout: float = 10) -> None:
    deadline = time.monotonic() + timeout
    while True:
        titles = _native_titles(proc)
        if expected in titles:
            return
        assert time.monotonic() < deadline, f"title {expected!r} not shown: {titles}"
        time.sleep(0.1)


def _tabs(page) -> list[dict]:
    return page.evaluate("Editor.tabs.list()")


def _wait_tabs(page, count: int, timeout: float = 20) -> list[dict]:
    deadline = time.monotonic() + timeout
    while True:
        tabs = _tabs(page)
        if len(tabs) == count and all(t["open"] for t in tabs):
            return tabs
        assert time.monotonic() < deadline, f"tabs: {tabs}"
        page.wait_for_timeout(100)


def _frame(page, port: int, timeout: float = 20):
    deadline = time.monotonic() + timeout
    while True:
        for frame in page.frames:
            if frame.url.startswith(f"http://127.0.0.1:{port}/"):
                with contextlib.suppress(Exception):
                    if frame.evaluate("!!(window.Editor && Editor.tabs === undefined && window.pywebview)"):
                        return frame
        assert time.monotonic() < deadline, f"no frame of port {port}"
        page.wait_for_timeout(100)


def _open(page, path: Path, count: int):
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(path))
    tabs = _wait_tabs(page, count)
    frame = _frame(page, tabs[-1]["port"])
    frame.wait_for_function("Editor.state.doc && Editor.state.doc.name === %s" % json.dumps(path.name))
    return frame


def _store(preferences_file: Path) -> dict:
    return json.loads((preferences_file.parent / "recents.json").read_text(encoding="utf-8"))


# ---- point 8 ------------------------------------------------------------------------------------

def test_point_8_the_native_title_follows_tab_change_save_and_close(browser, tmp_path):
    a = _pdf(tmp_path / "premier.pdf")
    b = _pdf(tmp_path / "second.pdf")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, _state):
        _wait_title(proc, f"premier.pdf : {TITLE}")
        frame = _open(page, b, 2)
        _wait_title(proc, f"second.pdf : {TITLE}")
        frame.evaluate(ROTATE)
        _wait_title(proc, f"second.pdf (modifié) : {TITLE}")
        frame.evaluate("Editor.api('/api/document/save', {json: {}}).then(() => Editor.refresh())")
        _wait_title(proc, f"second.pdf : {TITLE}")
        page.evaluate("Editor.tabs.activate(0)")
        _wait_title(proc, f"premier.pdf : {TITLE}")
        page.evaluate("Editor.tabs.close(1)")
        _wait_tabs(page, 1)
        _wait_title(proc, f"premier.pdf : {TITLE}")
        page.evaluate("Editor.closeDocument()")
        _wait_title(proc, TITLE)
        # a frame cannot set a title of its own words: only the state the host holds counts
        assert all(" - " not in t and "—" not in t for t in _native_titles(proc))


# ---- point 7 ------------------------------------------------------------------------------------

def test_point_7_the_last_session_reopens_in_its_tabs_in_order(browser, tmp_path, _preferences_file):
    a = _pdf(tmp_path / "un.pdf")
    b = _pdf(tmp_path / "deux.pdf")
    c = _pdf(tmp_path / "trois.pdf")
    first = tmp_path / "first"
    first.mkdir()
    with e31_window(a, first, browser.browser_type) as (_proc, page, _state):
        _open(page, b, 2)
        deadline = time.monotonic() + 10
        while _store(_preferences_file)["session"] != [str(a), str(b)]:
            assert time.monotonic() < deadline, _store(_preferences_file)
            time.sleep(0.1)
    # the window closed by its cross (WM_CLOSE) with two tabs: the next launch offers them
    second = tmp_path / "second"
    second.mkdir()
    with e31_window(c, second, browser.browser_type) as (_proc, page, _state):
        page.evaluate("Editor.closeDocument()")
        button = page.get_by_role("button", name="Rouvrir les onglets de la dernière session")
        expect(button).to_be_visible()
        assert len(_tabs(page)) == 1 and not _tabs(page)[0]["open"]  # never by itself
        button.click()
        tabs = _wait_tabs(page, 2)
        assert [t["name"] for t in tabs] == ["un.pdf", "deux.pdf"]


# ---- point 6 ------------------------------------------------------------------------------------

def test_point_6_two_tabs_write_the_list_together(browser, tmp_path, _preferences_file):
    a = _pdf(tmp_path / "hote.pdf")
    b = _pdf(tmp_path / "onglet1.pdf")
    c = _pdf(tmp_path / "onglet2.pdf")
    extra = [_pdf(tmp_path / f"lot {i:02d}.pdf", 1) for i in range(16)]
    with e31_window(a, tmp_path, browser.browser_type) as (_proc, page, _state):
        frame_b = _open(page, b, 2)
        frame_c = _open(page, c, 3)
        start = """(paths) => { window.__e47 = Promise.all(paths.map((p) =>
            Editor.api('/api/recents/open', {json: {path: p}, quiet: true}))); return true; }"""
        frame_b.evaluate(start, [str(p) for p in extra[:8]])
        frame_c.evaluate(start, [str(p) for p in extra[8:]])
        frame_b.evaluate("window.__e47.then(() => true)")
        frame_c.evaluate("window.__e47.then(() => true)")
        stored = sorted(e["path"] for e in _store(_preferences_file)["recents"])
        assert stored == sorted(str(p) for p in [a, b, c, *extra])
