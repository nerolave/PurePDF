"""Step 34, defect: « Enregistrer sous » onto the file another tab is writing is let through.

The guard of B18 (`takenBy` of app/static/onglets.js) knows a tab by the path its document has
now: a tab whose « Enregistrer sous » onto a new name is still being written (a big PDF, the NAS
of convention 3) keeps its old path until the write ends, and the new file does not exist yet.
« Enregistrer sous » of another tab onto that same name is then let through and says
« enregistré »; the slower write ends after it and replaces the file: the document of the faster
tab is gone from the disk while its tab shows it saved (no « modifié »: closing it asks nothing),
and two tabs hold one file (recette 34, point 2: a PDF is open in one tab only; point 6: nothing
is lost without being asked; point 9; B18).

The slow write is the one of step 31 (``/api/e31/slow-write`` of tests/test_e31_moteur.py, served
by the child of the frame). Expected: the second « Enregistrer sous » is refused (or waits for the
first one), so that at the end one tab at most holds nouveau.pdf. Skipped unless
EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pymupdf
import pytest

from test_e31_fermer_de_force import SEND, e31_window
from test_e34_onglets import ROTATE, _open, _pdf, _tabs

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


def _rotation(path) -> str:
    with pymupdf.open(path) as doc:
        return f"{doc.page_count} pages, page 1 turned {doc[0].rotation}"


def _on(tabs, path) -> list[dict]:
    found = []
    for t in tabs:
        try:
            if t["path"] and os.path.exists(t["path"]) and os.path.samefile(t["path"], path):
                found.append(t)
        except OSError:
            pass
    return found


def test_save_as_onto_the_name_another_tab_is_writing_is_refused(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    target = tmp_path / "nouveau.pdf"
    signal = tmp_path / "half-written"
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_b, frame = _open(page, b, 2)
            page.evaluate(DIALOG, str(target))
            # beta.pdf carries a change: since version 1.26 a document without any change is
            # copied as the bytes of its file, which the slow write below does not slow down
            frame.evaluate(ROTATE)
            frame.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
            # the engine of beta.pdf writes slowly (a big PDF, a NAS): half, then 10 s of pause
            frame.evaluate(SEND, ["/api/e31/slow-write", {"pause": 10, "signal": str(signal)}])
            page.wait_for_timeout(500)
            # « Enregistrer sous » of beta.pdf onto nouveau.pdf: its write starts
            frame.locator("#viewer").click(position={"x": 5, "y": 5})
            page.keyboard.press("Control+Shift+s")
            deadline = time.monotonic() + 15
            while not signal.exists():
                if time.monotonic() > deadline:
                    raise Precondition("the save of beta.pdf did not start its slow write")
                page.wait_for_timeout(100)
            if target.exists() or frame.evaluate("Editor.state.doc.path") != str(b):
                raise Precondition("the save of beta.pdf is not in progress")
            # meanwhile, « Enregistrer sous » of alpha.pdf (the first tab) onto the same name
            page.evaluate("Editor.tabs.activate(0)")
            page.wait_for_timeout(300)
            # a change of alpha.pdf, not saved yet: its page 1 turned
            page.evaluate(ROTATE)
            page.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
            page.locator("#viewer").click(position={"x": 5, "y": 5})
            page.keyboard.press("Control+Shift+s")
            page.wait_for_function("window.e34Asked.filter(a => a[0] === 'save').length >= 2")
            page.wait_for_timeout(3000)
            host_said_saved = page.evaluate("!!Editor.state.doc && Editor.state.doc.path === %r "
                                            "&& !Editor.state.doc.modified" % str(target))
            # the slow write of beta.pdf ends
            frame.wait_for_function("Editor.state.doc && Editor.state.doc.path === %r" % str(target),
                                    timeout=30000)
            page.wait_for_timeout(1500)
            tabs = _tabs(page)
            on_target = _on(tabs, target)
            assert len(on_target) <= 1, (
                f"« Enregistrer sous » of alpha.pdf onto {target}, which beta.pdf was still writing, "
                f"was let through (the first tab says it saved, not modified: {host_said_saved}); the "
                f"slower write then replaced it: the file has {_pages(target)} pages (beta), the turned "
                f"page of alpha is on no disk (alpha.pdf {_rotation(a)}), and {len(on_target)} tabs hold it: "
                f"{[(t['kind'], t['name'], t['modified']) for t in on_target]}")
        finally:
            state["killed"] = True
            proc.kill()
