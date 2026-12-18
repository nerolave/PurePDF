"""Step 34, closing ergonomics: an empty band stays at the top once a single frame tab remains.

Defect: open a second PDF (a tab served in an iframe), then close the first tab (the host) by its
cross. One tab remains, so the bar of tabs hides (one document keeps the page of the mock-up), but
the iframe of the remaining document stays 34 px below the top of the window: an empty band of the
colour of the host fills the place of the hidden bar, above the toolbar of the document.

Expected: with the bar hidden, the remaining document fills the window from its top, as the host
does; or the bar stays shown over that band. Nothing of the host body shows at the top.

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (real window).
"""

from __future__ import annotations

import os

import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _open, _pdf, _tabs, _wait_tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


class PreconditionError(Exception):
    pass


TOP = """() => { const e = document.elementFromPoint(Math.round(innerWidth / 2), 12);
  const f = document.getElementById('e34-frames').getBoundingClientRect();
  return {at: e ? e.tagName + '#' + (e.id || '') : null, frames_top: f.top,
          shows: !!e && (e.tagName === 'IFRAME' || !!e.closest('#e34-bar')),
          bar: getComputedStyle(document.getElementById('e34-bar')).display}; }"""


def test_no_empty_band_at_the_top_when_one_frame_tab_remains(browser, tmp_path):
    a = _pdf(tmp_path / "premier.pdf", 2)
    b = _pdf(tmp_path / "second.pdf", 2)
    with e31_window(a, tmp_path, browser.browser_type) as (_proc, page, _state):
        _open(page, b, 2)
        page.get_by_role("button", name="Fermer l'onglet premier.pdf").click()
        tabs = _wait_tabs(page, 1)
        page.wait_for_timeout(500)
        # precondition: one tab, the one of an iframe, with its document
        if not (tabs[0]["kind"] == "frame" and tabs[0]["open"] and tabs[0]["name"] == "second.pdf"):
            raise PreconditionError(f"one frame tab with second.pdf expected: {tabs}")
        top = page.evaluate(TOP)
        # the top of the window shows the bar or the document, never the empty body of the host
        assert top["shows"], f"empty band at the top of the window: {top}"
