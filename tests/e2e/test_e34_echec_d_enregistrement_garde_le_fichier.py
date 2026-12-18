"""Step 34, defect: a save that fails keeps its file claimed: « Ouvrir » of that file opens nothing.

The claims of app/static/onglets.js (`claims`, `holderOf`) count the file a save of a tab is
writing, from `before` of `Editor.watchCalls` to its `after`. `after` is told only of a call that
succeeded (app/static/core.js, `api`): a save that the engine refuses or fails (the file is
read-only, or opened by another program as Acrobat holds it) has answered, nothing is being
written any more, yet its claim stays for 10 minutes (WRITING_MS). Meanwhile no tab holds that
file, and « Ouvrir » of it (`openPath`, as Ctrl+O and a PDF from the Explorer do) finds it
« already open » in the tab whose save failed: that tab is shown, the file is not opened.

Expected (recette 34, point 2: « Ouvrir » opens the PDF in a tab; a PDF is redirected to a tab
only if it is open there; announced contract: a claim is let go at the reply): once the failed
save has answered, « Ouvrir » of the file opens it in a tab. Skipped unless
EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import stat
import time

import pymupdf
import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _open, _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

DIALOG = """(saved) => {
  const api = window.pywebview.api;
  window.e34Asked = [];
  api.e34_pick_save_path = async (suggested) => { window.e34Asked.push(['save', suggested]); return saved; };
  api.pick_files = async () => null;
}"""


class Precondition(Exception):
    pass


def _pages(path) -> int:
    with pymupdf.open(path) as doc:
        return doc.page_count


def _holders(tabs, path) -> list[dict]:
    found = []
    for t in tabs:
        try:
            if t["open"] and t["path"] and os.path.samefile(t["path"], path):
                found.append(t)
        except OSError:
            pass
    return found


def test_a_failed_save_as_does_not_keep_its_file_from_being_opened(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    g = _pdf(tmp_path / "gamma.pdf", 4, "gamma")
    os.chmod(g, stat.S_IREAD)  # as a PDF another program holds: no save can replace it
    try:
        with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
            try:
                _tabs_b, frame = _open(page, b, 2)
                page.evaluate(DIALOG, str(g))
                # « Enregistrer sous » of beta.pdf onto gamma.pdf: the engine cannot write it
                frame.locator("#viewer").click(position={"x": 5, "y": 5})
                page.keyboard.press("Control+Shift+s")
                deadline = time.monotonic() + 15
                while not page.evaluate("window.e34Asked.length >= 1"):
                    if time.monotonic() > deadline:
                        raise Precondition("the « Enregistrer sous » of beta.pdf asked for no file")
                    page.wait_for_timeout(100)
                deadline = time.monotonic() + 15
                while not frame.evaluate("!!document.querySelector('#messages .message.error')"):
                    if time.monotonic() > deadline:
                        raise Precondition("the save of beta.pdf onto gamma.pdf did not fail")
                    page.wait_for_timeout(100)
                if frame.evaluate("Editor.state.doc.path") != str(b) or _pages(g) != 4:
                    raise Precondition("the failed save changed a file or the path of beta.pdf")
                if _holders(_tabs(page), g):
                    raise Precondition("a tab holds gamma.pdf before it is opened")
                # the other program lets go of gamma.pdf; the first tab opens it (« Ouvrir »)
                os.chmod(g, stat.S_IREAD | stat.S_IWRITE)
                page.evaluate("Editor.tabs.activate(0)")
                page.wait_for_timeout(500)
                page.evaluate("(p) => Editor.tabs.openPath(p)", str(g))
                deadline = time.monotonic() + 15
                tabs = _tabs(page)
                while not _holders(tabs, g) and time.monotonic() < deadline:
                    page.wait_for_timeout(200)
                    tabs = _tabs(page)
                assert _holders(tabs, g), (
                    "« Ouvrir » of gamma.pdf, which no tab holds (the save of beta.pdf onto it failed and "
                    "answered), opened nothing within 15 s: the tab of the failed save keeps it claimed; "
                    f"tabs: {[(t['kind'], t['name'], t['path'], t['open'], t['active']) for t in tabs]}")
            finally:
                state["killed"] = True
                proc.kill()
    finally:
        os.chmod(g, stat.S_IREAD | stat.S_IWRITE)
