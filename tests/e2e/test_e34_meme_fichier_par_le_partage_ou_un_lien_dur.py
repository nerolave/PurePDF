"""Step 34, defect (regression of B21: one file reached by another path counts as another file).

The fix of B21 asks the window for the real file of a path (real_path of app/window.py:
os.path.realpath, case folded) and compares the strings it gives. realpath follows junctions,
links of folder, subst drives and short 8.3 names, but gives a different string for other paths
of the same file: the same share reached by two names of server (here the share C$ of this PC
by `\\\\localhost` against its local path; on the PC of the user the NAS of convention 3 by its
name and by its address, or a drive mapped by one and a path of the other), and a hard link.

Effects, as in B18 and B21 (recette 34, point 2: a PDF is open in one tab only; point 6: nothing
lost without being asked):
* « Enregistrer sous » in beta.pdf onto `\\\\localhost\\C$\\...\\alpha.pdf`, the file of the
  first tab, is let through; two tabs then hold alpha.pdf, and Ctrl+S of the older copy writes
  over the newer without a question;
* opening alpha.pdf by that share path, or by a hard link of it, opens a second copy instead of
  activating its tab.

Expected: the save is refused as the one onto the local path of alpha.pdf (B18), and each
opening by another path activates the tab of alpha.pdf; one tab only on that file.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os

import pymupdf
import pytest

from test_e31_fermer_de_force import e31_window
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


def _share_path(path) -> str:
    """The same file by the administrative share of this PC (\\\\localhost\\C$\\...)."""
    full = os.path.abspath(str(path))
    other = "\\\\localhost\\" + full[0] + "$" + full[2:]
    try:
        same = os.path.exists(other) and os.path.samefile(other, full)
    except OSError:
        same = False
    if not same:
        raise Precondition(f"{other} does not reach {full} on this PC")
    return other


def _on(tabs, path) -> list[dict]:
    found = []
    for t in tabs:
        try:
            if t["path"] and os.path.exists(t["path"]) and os.path.samefile(t["path"], path):
                found.append(t)
        except OSError:
            pass
    return found


def test_save_as_onto_the_file_of_another_tab_by_its_share_path_is_refused(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    other = _share_path(a)
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_b, frame = _open(page, b, 2)
            page.evaluate(DIALOG, other)
            # « Enregistrer sous » of beta.pdf onto \\localhost\C$\...\alpha.pdf
            frame.locator("#viewer").click(position={"x": 5, "y": 5})
            page.keyboard.press("Control+Shift+s")
            page.wait_for_function("window.e34Asked.some(a => a[0] === 'save')")
            page.wait_for_timeout(3000)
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


@pytest.mark.parametrize("form", ["share", "hard_link"])
def test_opening_the_file_of_a_tab_by_another_path_activates_that_tab(browser, tmp_path, form):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    if form == "share":
        other = _share_path(a)
    else:
        other = str(tmp_path / "autre nom.pdf")
        os.link(a, other)
        if not os.path.samefile(other, a):
            raise Precondition("the hard link is not the same file as alpha.pdf")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _open(page, b, 2)
            page.evaluate("(p) => Editor.tabs.openPath(p)", other)
            page.wait_for_timeout(4000)
            tabs = _tabs(page)
            on_alpha = _on(tabs, a)
            assert len(tabs) == 2 and len(on_alpha) == 1, (
                f"opening {other}, the file of the first tab by another path ({form}), gave "
                f"{len(tabs)} tabs, {len(on_alpha)} on alpha.pdf: {[(t['name'], t['path']) for t in tabs]}")
        finally:
            state["killed"] = True
            proc.kill()
