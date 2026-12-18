"""Step 34, defect: « Enregistrer sous » onto the file another tab is opening is let through.

The guard of B18 (`takenBy` of app/static/onglets.js, `holderOf(path, self, false)`) counts only
the tabs whose document is open: a tab still opening a file (`loading`, `want`) is skipped. Since
the fix of B23 an opening no longer holds the others: while the engine of the first tab does not
answer (the case of the banner « Attendre » or « Fermer de force » of step 31, a big PDF read from
the NAS of convention 3), the user goes on in another tab. « Enregistrer sous » there onto the
file the first tab is opening writes over it; when the engine of the first tab answers, it opens
that file too: two tabs hold one file, and Ctrl+S of either writes over the other without a
question (recette 34, point 2: a PDF is open in one tab only; point 6: nothing is lost without
being asked; B18).

The block is the one of step 31 (``/api/e31/hold`` holds the lock of the document of the first
tab). Expected: the save onto gamma.pdf is refused as onto the file of an open tab (or the
opening, once its engine answers, activates the tab that holds it): at the end one tab at most
holds gamma.pdf. Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pymupdf
import pytest

from test_e31_fermer_de_force import SEND, e31_window, release
from test_e34_onglets import _frame, _pdf, _tabs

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


def _on(tabs, path) -> list[dict]:
    found = []
    for t in tabs:
        try:
            if t["path"] and os.path.exists(t["path"]) and os.path.samefile(t["path"], path):
                found.append(t)
        except OSError:
            pass
    return found


def test_save_as_onto_the_file_a_tab_is_opening_is_refused(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    g = _pdf(tmp_path / "gamma.pdf", 4, "gamma")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            # the first tab, alone, closes its document: the window stays on the screen of the launch
            page.evaluate("Editor.closeDocument()")
            page.wait_for_function("!Editor.state.doc", timeout=10000)
            if len(_tabs(page)) != 1:
                raise Precondition(f"the first tab is not alone: {_tabs(page)}")
            # its engine stops answering (step 31), then gamma.pdf is asked there
            page.evaluate(SEND, ["/api/e31/hold", {"seconds": 40}])
            page.wait_for_timeout(500)
            page.evaluate("(p) => { Editor.tabs.openPath(p); }", str(g))
            page.wait_for_timeout(1500)
            if page.evaluate("!!Editor.state.doc"):
                raise Precondition("gamma.pdf opened although the engine of the first tab is held")
            # beta.pdf in a tab of its own, as from the Explorer (B23 fixed)
            page.evaluate("(p) => { Editor.tabs.openPath(p); }", str(b))
            deadline = time.monotonic() + 20
            beta = None
            while beta is None:
                beta = next((t for t in _tabs(page) if t["open"] and t["name"] == "beta.pdf"), None)
                if beta is None:
                    if time.monotonic() > deadline:
                        raise Precondition(f"beta.pdf has no tab of its own: {_tabs(page)}")
                    page.wait_for_timeout(200)
            frame = _frame(page, beta["port"])
            frame.wait_for_function("Editor.state.doc && Editor.state.doc.name === 'beta.pdf'")
            page.evaluate(DIALOG, str(g))
            # « Enregistrer sous » of beta.pdf onto gamma.pdf, which the first tab is opening
            frame.locator("#viewer").click(position={"x": 5, "y": 5})
            page.keyboard.press("Control+Shift+s")
            page.wait_for_function("window.e34Asked.some(a => a[0] === 'save')")
            page.wait_for_timeout(3000)
            saved_over = _pages(g) == 2
            # the engine of the first tab answers again: its opening of gamma.pdf goes on
            release(page)
            page.wait_for_timeout(5000)
            tabs = _tabs(page)
            on_gamma = _on(tabs, g)
            assert len(on_gamma) <= 1, (
                f"« Enregistrer sous » of beta.pdf onto {g}, which the first tab was opening, was let "
                f"through (gamma.pdf now has the {_pages(g)} pages of beta: {saved_over}); once its engine "
                f"answered, the first tab opened it too: {len(on_gamma)} tabs hold gamma.pdf: "
                f"{[(t['kind'], t['name'], t['path']) for t in on_gamma]}")
        finally:
            state["killed"] = True
            proc.kill()
