"""Step 34, defect: closing a tab in the background by its cross shows another document than the one
the user was working on (recette 34, points 4 and 5).

Three PDF open, the first tab shown. A click on the cross of the third tab, which has no change (no
question), closes it, but the window then shows the second tab: ``closeTab`` activates the tab it
closes, and ``removeTab`` activates the neighbour of the closed tab, never the tab that was shown
before. The user, who only wanted to drop a tab he no longer needs, is moved off his document, and
his next keys (Ctrl+Z, Suppr) go to another one.

Expected: closing a tab that is not shown, without question, leaves the shown tab as it is.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os

import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _open, _pdf, _tab, _tabs, _wait_tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


class Precondition(Exception):
    pass


def _active(page) -> list[str]:
    return [t["name"] for t in _tabs(page) if t["active"]]


def test_closing_a_tab_in_the_background_keeps_the_tab_shown(browser, tmp_path):
    a = _pdf(tmp_path / "travail.pdf", 3, "travail")
    b = _pdf(tmp_path / "voisin.pdf", 2, "voisin")
    c = _pdf(tmp_path / "inutile.pdf", 2, "inutile")
    with e31_window(a, tmp_path, browser.browser_type) as (_proc, page, _state):
        _open(page, b, 2)
        _open(page, c, 3)
        _tab(page, "travail.pdf").click()
        page.wait_for_timeout(400)
        page.locator("#viewer").click(position={"x": 5, "y": 5})
        if _active(page) != ["travail.pdf"]:
            raise Precondition(f"the first tab is not shown: {_tabs(page)}")
        if any(t["modified"] for t in _tabs(page)):
            raise Precondition(f"a tab has changes, its closing would ask: {_tabs(page)}")
        _tab(page, "inutile.pdf").locator(".e34-x").click()
        _wait_tabs(page, 2)
        page.wait_for_timeout(500)
        assert _active(page) == ["travail.pdf"], (
            f"the cross of a tab in the background left another document shown: {_active(page)}")
