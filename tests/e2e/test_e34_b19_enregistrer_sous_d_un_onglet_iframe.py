"""B19 of step 34: « Enregistrer sous » of a tab in a frame, onto its own file, was refused.

The host wraps its dialog of Windows (`pick_save_path`) to refuse a path open in another tab (B18);
the relay of a frame went through that wrapper, which judged the path for the host, not for the
frame: the frame's own file counted as « open in another tab », the save was dropped and the
warning shown in the host. Expected: a frame saves onto its own file as the host does (recette 34,
point 9: « Enregistrer sous » acts on the document of the tab shown); onto the file of another tab,
the refusal stays (B18). The dialog of Windows is answered by the test at
`window.pywebview.api.e34_pick_save_path`, never shown. Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os

import pymupdf
import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import ROTATE, _open, _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

ANSWER = """(path) => {
  window.e34Saved = [];
  window.pywebview.api.e34_pick_save_path = async (suggested) => { window.e34Saved.push(suggested); return path; };
}"""


class Precondition(Exception):
    pass


def test_a_frame_saves_as_onto_its_own_file_and_not_onto_another_tab(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 2, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    with e31_window(a, tmp_path, browser.browser_type) as (_proc, page, _state):
        _tabs_b, frame = _open(page, b, 2)
        if not page.evaluate("typeof window.pywebview.api.pick_save_path === 'function'"):
            raise Precondition("no native save dialog in the host")
        frame.evaluate(ROTATE)
        frame.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
        # onto its own file: saved, as in the host
        page.evaluate(ANSWER, str(b))
        frame.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("Control+Shift+s")
        page.wait_for_function("window.e34Saved.length === 1")
        frame.wait_for_function("!Editor.state.doc.modified", timeout=10000)
        with pymupdf.open(b) as doc:
            assert doc[0].rotation == 90
        # onto the file of the other tab: refused, said in the frame (B18 stays)
        frame.evaluate(ROTATE)
        frame.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
        page.evaluate(ANSWER, str(a))
        frame.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("Control+Shift+s")
        page.wait_for_function("window.e34Saved.length === 1")
        frame.wait_for_function("[...document.querySelectorAll('#messages .message')].some("
                                "m => m.textContent.includes('ouvert dans un autre onglet'))", timeout=10000)
        assert frame.evaluate("Editor.state.doc.modified") is True
        with pymupdf.open(a) as doc:
            assert doc.page_count == 2 and "alpha" in doc[0].get_text()
        assert [t["name"] for t in _tabs(page)] == ["alpha.pdf", "beta.pdf"]
        # leave nothing to ask at the closing
        frame.evaluate("Editor.api('/api/document/undo', {json: {}}).then(() => Editor.refresh())")
        frame.wait_for_function("!Editor.state.doc.modified")
