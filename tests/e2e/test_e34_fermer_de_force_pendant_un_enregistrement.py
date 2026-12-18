"""Step 34, defect: after « Fermer de force » of a hung save, its file cannot be opened again.

The claims of app/static/onglets.js (`claims`, `holderOf`) count the file a save of a tab is
writing, from `before` of `Editor.watchCalls` until its `after`, which is told only of a call that
succeeded. A save stuck in an engine that does not answer (step 31: a long computation, a NAS
gone) never succeeds: « Fermer de force » kills that engine, the tab starts again on the empty
screen with a new engine, and nothing can write that file any more; yet the tab keeps its claim
for 10 minutes (WRITING_MS). « Ouvrir » of the file in that time (`openPath`, as Ctrl+O and a
PDF from the Explorer do) finds it « already open » in the forced tab, which holds no document:
the empty screen is shown and the file is not opened.

Expected (recette 34, point 2: « Ouvrir » opens the PDF in a tab; point 8: after « Fermer de
force », the tab is usable again): once the tab is forced, « Ouvrir » of its file opens it.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pytest
from playwright.sync_api import expect

from test_e31_fermer_de_force import BANNER, SEND, e31_window
from test_e34_onglets import ROTATE, _frame, _open, _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

DIALOG = """() => {
  const api = window.pywebview.api;
  api.e34_pick_save_path = async () => null;
  api.pick_files = async () => null;
}"""


class Precondition(Exception):
    pass


def _holders(tabs, path) -> list[dict]:
    found = []
    for t in tabs:
        try:
            if t["open"] and t["path"] and os.path.samefile(t["path"], path):
                found.append(t)
        except OSError:
            pass
    return found


def test_the_file_of_a_save_forced_closed_opens_again(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            tabs, frame = _open(page, b, 2)
            page.evaluate(DIALOG)
            port = tabs[-1]["port"]
            frame.evaluate(ROTATE)
            frame.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
            # the engine of beta.pdf stops answering; « Enregistrer » (Ctrl+S) of beta.pdf waits for it
            frame.evaluate(SEND, ["/api/e31/hold", {"seconds": 120}])
            page.wait_for_timeout(300)
            frame.locator("#viewer").click(position={"x": 5, "y": 5})
            page.keyboard.press("Control+s")
            banner = frame.locator(BANNER)
            expect(banner).to_be_visible(timeout=15000)
            banner.get_by_role("button", name="Fermer de force", exact=True).click()
            # the tab of beta.pdf starts again on the empty screen, with a new engine
            deadline = time.monotonic() + 20
            while True:
                tabs = _tabs(page)
                t = [x for x in tabs if x["kind"] == "frame"]
                if len(tabs) == 2 and t and not t[0]["open"] and t[0]["port"] != port:
                    break
                if time.monotonic() > deadline:
                    raise Precondition(f"the tab of beta.pdf was not forced to the empty screen: {tabs}")
                page.wait_for_timeout(200)
            forced = _frame(page, t[0]["port"])
            forced.wait_for_function("window.Editor && Editor.ready && !Editor.state.doc", timeout=15000)
            if _holders(tabs, b):
                raise Precondition("a tab holds beta.pdf after the forced close")
            # « Ouvrir » of beta.pdf again, from the first tab
            page.evaluate("Editor.tabs.activate(0)")
            page.wait_for_timeout(500)
            page.evaluate("(p) => Editor.tabs.openPath(p)", str(b))
            deadline = time.monotonic() + 15
            tabs = _tabs(page)
            while not _holders(tabs, b) and time.monotonic() < deadline:
                page.wait_for_timeout(200)
                tabs = _tabs(page)
            assert _holders(tabs, b), (
                "« Ouvrir » of beta.pdf after « Fermer de force » of its hung save opened nothing within "
                "15 s: the forced tab, empty, keeps the file claimed; tabs: "
                f"{[(x['kind'], x['name'], x['path'], x['open'], x['active']) for x in tabs]}")
        finally:
            state["killed"] = True
            proc.kill()
