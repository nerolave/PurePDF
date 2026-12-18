"""« Imprimer » in a second tab heads its sheets with the name of that tab (fix of 2026-12-07).

Seen by the human: the print of a second tab looked like that of the first one. A second tab lives
in an iframe of the window (step 34); in the real WebView2 its sheets showed its own pages, but
headed by the title of the window page, the name of the first tab (« premier.pdf »), seen on a
screenshot of the print preview. The tab now lends its name to the window page while it prints.

Skipped unless EDITOR_TEST_REAL_WINDOW=1, as every test of the tabs (step 34).
"""

from __future__ import annotations

import os

import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _open, _pdf

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

# window.print() of the frame recorded instead of the dialog of WebView2: the pages of its print view
STUB = ("() => { window.__printed = []; window.print = () => window.__printed.push("
        "document.querySelectorAll('#print-view img').length); }")
# every title of the window page (the header of the sheets), recorded as it changes
TITLES = """() => { window.__titles = []; new MutationObserver(() => window.__titles.push(document.title))
             .observe(document.querySelector('title'), {childList: true, characterData: true, subtree: true}); }"""


def test_the_sheets_of_a_second_tab_are_headed_by_its_name(browser, tmp_path):
    a = _pdf(tmp_path / "premier.pdf", 2)
    b = _pdf(tmp_path / "second.pdf", 3)
    with e31_window(a, tmp_path, browser.browser_type) as (_proc, page, _state):
        _tabs, frame = _open(page, b, 2)
        before = page.evaluate("document.title")
        assert before.startswith("premier.pdf")
        page.evaluate(TITLES)
        frame.evaluate(STUB)
        frame.locator("#btn-print").click()
        frame.locator("#print-scope-dialog[open]").wait_for(timeout=10_000)
        page.keyboard.press("Enter")
        frame.wait_for_function("window.__printed.length === 1", timeout=20_000)
        assert frame.evaluate("window.__printed") == [3]
        page.wait_for_function("(t) => document.title === t", arg=before, timeout=10_000)
        titles = page.evaluate("window.__titles")
        assert titles and titles[0].startswith("second.pdf") and titles[-1] == before, titles
