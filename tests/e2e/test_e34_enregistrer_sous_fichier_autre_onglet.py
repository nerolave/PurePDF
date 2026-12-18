"""Step 34, defect: « Enregistrer sous » in a tab onto the file of another open tab leaves two tabs on
the same file; the other tab then saves its own older copy over it, without a question, and the
tab of the « Enregistrer sous » still says its document is saved there (recette 34, point 2: a PDF
is open in one tab only, never in a second copy; point 6: nothing lost without being asked).

Two tabs: alpha.pdf (the host, 3 pages) and beta.pdf (a frame, 2 pages). In beta.pdf, Ctrl+Maj+S
and alpha.pdf chosen in the dialog (Windows asks before replacing: the user said yes): alpha.pdf
on disk now holds the 2 pages of beta. The bar has two tabs on alpha.pdf. In the first one, a page
turned and Ctrl+S: alpha.pdf on disk holds its 3 pages again, with no question; the second tab
still shows alpha.pdf saved (no dot), its 2 pages are on no disk, and closing it asks nothing.

Expected: after « Enregistrer sous » onto the file of another tab, one tab only shows that file
(the save refused, or the other tab no longer on it), so that no save overwrites another silently.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os

import pymupdf
import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import ROTATE, STUB, _open, _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


class Precondition(Exception):
    pass


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path)) if path else ""


def _pages(path) -> int:
    with pymupdf.open(path) as doc:
        return doc.page_count


def test_save_as_onto_the_file_of_another_tab_leaves_one_tab_on_it(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_b, frame = _open(page, b, 2)
            page.evaluate(STUB, [None, str(a)])
            # « Enregistrer sous » of beta.pdf onto alpha.pdf (the dialog of Windows said yes)
            frame.locator("#viewer").click(position={"x": 5, "y": 5})
            page.keyboard.press("Control+Shift+s")
            page.wait_for_function("window.e34Asked.some(a => a[0] === 'save')")
            page.wait_for_timeout(2500)
            saved_over = _pages(a) == 2
            on_alpha = [t for t in _tabs(page) if _norm(t["path"]) == _norm(str(a))]
            # the first tab, older copy of alpha.pdf: a page turned, Ctrl+S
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
            assert not saved_over or len(on_alpha) <= 1, (
                f"« Enregistrer sous » onto alpha.pdf, open in another tab, left {len(on_alpha)} tabs on it; "
                f"then Ctrl+S in the first one wrote {_pages(a)} pages over the 2 of beta, without a question, "
                f"while the other tab says saved: {[(t['name'], t['modified']) for t in after]}")
        finally:
            state["killed"] = True
            proc.kill()
