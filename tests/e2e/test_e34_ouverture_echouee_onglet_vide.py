"""Step 34, defect: a PDF that cannot be opened leaves an empty tab « Sans document » behind, which the
next « Ouvrir » made from a document does not use again (recette 34, point 2).

« Ouvrir » (Ctrl+O) in a tab with a document asks for a damaged file: a new tab is made and shown
before the file is read; the reading fails (« Ce fichier n'est pas un PDF lisible. ») and the new tab
stays, empty, with its own engine, while the user is moved off his document. Back on his document,
the next « Ouvrir » of a good PDF makes yet another tab: the empty one is never used again, and each
failed opening (damaged file, password refused) adds one more.

Expected: once the good PDF is open, no empty tab is left (the failed one removed, or used again).
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import STUB, _frame, _open, _pdf, _tab, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


class Precondition(Exception):
    pass


def _until(page, check, timeout=20):
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            return False
        page.wait_for_timeout(100)
    return True


def test_a_failed_opening_leaves_no_empty_tab(browser, tmp_path):
    a = _pdf(tmp_path / "premier.pdf", 2)
    b = _pdf(tmp_path / "document.pdf", 2)
    good = _pdf(tmp_path / "bon.pdf", 2)
    bad = tmp_path / "abime.pdf"
    bad.write_bytes(b"%PDF-1.7\n not a pdf at all\n%%EOF\n")
    with e31_window(a, tmp_path, browser.browser_type) as (_proc, page, _state):
        _tabs_b, frame = _open(page, b, 2)
        # « Ouvrir » (Ctrl+O) in the tab of document.pdf, the dialog of Windows answering abime.pdf
        page.evaluate(STUB, [str(bad), None])
        frame.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("Control+o")
        if not _until(page, lambda: len(_tabs(page)) == 3 and all(t["port"] for t in _tabs(page)[1:])):
            raise Precondition(f"no tab was made for the damaged file: {_tabs(page)}")
        failed = next(t for t in _tabs(page) if t["port"] and t["name"] != "document.pdf")
        failed_frame = _frame(page, failed["port"])
        if not _until(page, lambda: "n'est pas un PDF lisible" in failed_frame.evaluate(
                "document.getElementById('messages').textContent")):
            raise Precondition("the damaged file was not refused with its message")
        # back on document.pdf, « Ouvrir » of a good PDF
        _tab(page, "document.pdf").click()
        page.wait_for_timeout(300)
        page.evaluate(STUB, [str(good), None])
        frame.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("Control+o")
        if not _until(page, lambda: any(t["name"] == "bon.pdf" and t["open"] for t in _tabs(page))):
            raise Precondition(f"bon.pdf was not opened: {_tabs(page)}")
        page.wait_for_timeout(500)
        empty = [t for t in _tabs(page) if not t["open"]]
        assert empty == [], f"a failed opening left an empty tab: {_tabs(page)}"
