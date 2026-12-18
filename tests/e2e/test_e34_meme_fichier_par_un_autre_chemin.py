"""Step 34, defect (B18 under another form): the tabs judge « the same file » by comparing two path
strings (samePath of app/static/onglets.js: slashes and case only), so one file reached by another
form of path (a junction or a link of folder here; on this PC a mapped drive and its UNC path of the
NAS, a subst drive, a short 8.3 name) counts as another file: « Enregistrer sous » in one tab onto
the file of another tab is let through, two tabs then hold the same file, and the older copy saves
over the newer without a question (recette 34, point 2: a PDF is open in one tab only; point 6:
nothing lost without being asked). « Ouvrir » of that file by the other form also opens a second
copy instead of activating its tab (point 2).

Folder `reel` holds alpha.pdf; `lien` is a junction to `reel` (no right of administrator needed):
`lien\\alpha.pdf` and `reel\\alpha.pdf` are the same file (os.path.samefile).

Expected: the save onto `lien\\alpha.pdf` from beta.pdf is refused like the one onto `reel\\alpha.pdf`
(B18), and opening `lien\\alpha.pdf` activates the tab of alpha.pdf; one tab only on that file.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import _winapi
import os

import pymupdf
import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import ROTATE, _open, _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

# the dialog of Windows answered in the page, under the check of the tabs (onglets.js keeps it as
# e34_pick_save_path): the path the user would have chosen by the other form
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


def _folders(tmp_path):
    real = tmp_path / "reel"
    real.mkdir()
    link = tmp_path / "lien"
    _winapi.CreateJunction(str(real), str(link))
    return real, link


def _on(tabs, path) -> list[dict]:
    return [t for t in tabs if t["path"] and os.path.exists(t["path"]) and os.path.samefile(t["path"], path)]


def test_save_as_onto_the_file_of_another_tab_by_another_path_is_refused(browser, tmp_path):
    real, link = _folders(tmp_path)
    a = _pdf(real / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    other = link / "alpha.pdf"
    if not os.path.samefile(other, a) or os.path.normcase(str(other)) == os.path.normcase(str(a)):
        raise Precondition("the junction does not give a second path of alpha.pdf")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_b, frame = _open(page, b, 2)
            page.evaluate(DIALOG, str(other))
            # « Enregistrer sous » of beta.pdf onto lien\alpha.pdf (Windows asked before replacing)
            frame.locator("#viewer").click(position={"x": 5, "y": 5})
            page.keyboard.press("Control+Shift+s")
            page.wait_for_function("window.e34Asked.some(a => a[0] === 'save')")
            page.wait_for_timeout(2500)
            saved_over = _pages(a) == 2
            on_alpha = _on(_tabs(page), a)
            # the host, older copy of alpha.pdf: a page turned, Ctrl+S, no question
            page.evaluate("Editor.tabs.activate(0)")
            page.wait_for_timeout(300)
            if page.evaluate("Editor.state.doc.page_count") != 3:
                raise Precondition("the first tab does not hold the 3 pages of alpha.pdf")
            page.evaluate(ROTATE)
            page.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
            page.locator("#viewer").click(position={"x": 5, "y": 5})
            page.keyboard.press("Control+s")
            page.wait_for_function("!Editor.state.doc.modified", timeout=10000)
            after = _tabs(page)
            assert not saved_over and len(on_alpha) <= 1, (
                f"« Enregistrer sous » onto {other} (the file {a} of the first tab) was let through: "
                f"alpha.pdf overwritten by the 2 pages of beta: {saved_over}, tabs on that file: "
                f"{[(t['name'], t['path']) for t in on_alpha]}; Ctrl+S in the first tab then wrote "
                f"{_pages(a)} pages over it without a question: {[(t['name'], t['modified']) for t in after]}")
        finally:
            state["killed"] = True
            proc.kill()


def test_opening_the_file_of_a_tab_by_another_path_activates_that_tab(browser, tmp_path):
    real, link = _folders(tmp_path)
    a = _pdf(real / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    other = link / "alpha.pdf"
    if not os.path.samefile(other, a) or os.path.normcase(str(other)) == os.path.normcase(str(a)):
        raise Precondition("the junction does not give a second path of alpha.pdf")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _open(page, b, 2)
            page.evaluate("(p) => Editor.tabs.openPath(p)", str(other))
            page.wait_for_timeout(4000)
            tabs = _tabs(page)
            on_alpha = _on(tabs, a)
            assert len(tabs) == 2 and len(on_alpha) == 1, (
                f"opening {other}, the file of the first tab by another path, gave {len(tabs)} tabs, "
                f"{len(on_alpha)} on alpha.pdf: {[(t['name'], t['path']) for t in tabs]}")
        finally:
            state["killed"] = True
            proc.kill()
