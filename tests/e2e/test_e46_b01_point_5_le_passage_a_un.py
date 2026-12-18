"""Step 46, B01: point 5 « à un autre onglet », proven in the real window.

Defect: no test proved that the highlight of the field aimed at goes when another tab is shown.
Tabs only exist in the real window (onglets.js: the first document is the page of the window,
« the host », every other one an iframe of it, served by a child of its own; a hidden tab is not
reloaded), so the test drives the real window as test_e34_onglets.py does.

Expected (recette 46, point 5): two tabs holding a form; a field aimed at in one tab is first
shown on both sides of that tab (its control on the page, its row in the panel « Formulaire »,
the tag); once the other tab is shown by the real gesture (a click on its tab, or Ctrl+Tab), the
tab shown has no highlight on either side. Both ways are walked: host to frame by a click on the
tab, frame to host by Ctrl+Tab.

Whether the tab shown again finds its field aimed at is not settled by the recette: it is not
asserted. The state seen is printed (read it with -rA).

Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os

import pytest
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f
from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _frame, _open, _tab, _tabs
from test_e46_b02_point_5_l_autre_outil_est import MARKED_JS

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

NOTHING = {"page": [], "panel": [], "tag": None}


def _marked(target):
    """What `target` (the host page or the frame of a tab) shows as aimed at."""
    target.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")
    return target.evaluate(MARKED_JS)


def _form_ready(target, ui):
    target.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(target, "Formulaire")
    target.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")


def _aim(target, label):
    """Click the field `label` on the page of `target`; it is then shown on both sides."""
    control = target.locator("#form-layer").get_by_label(label, exact=True)
    key = control.get_attribute("data-key")
    control.click()
    got = _marked(target)
    assert got == {"page": [key], "panel": [key], "tag": label}, got


def test_the_tab_shown_has_no_highlight(browser, tmp_path, ui):
    a = tmp_path / "alpha.pdf"
    a.write_bytes(f.kinds_pdf())
    b = tmp_path / "beta.pdf"
    b.write_bytes(f.kinds_pdf())
    with e31_window(a, tmp_path, browser.browser_type) as (_proc, page, _state):
        _form_ready(page, ui)
        tabs, frame = _open(page, b, 2)
        assert [t["name"] for t in tabs] == ["alpha.pdf", "beta.pdf"] and tabs[1]["active"]
        _form_ready(frame, ui)

        # host to frame, by a click on the tab: the field aimed at in « alpha » ...
        _tab(page, "alpha.pdf").click()
        expect(_tab(page, "alpha.pdf")).to_have_attribute("aria-selected", "true")
        expect(page.locator("#e34-frames")).to_be_hidden()
        _aim(page, "nom")
        # ... and « beta » shown has nothing aimed at
        _tab(page, "beta.pdf").click()
        expect(_tab(page, "beta.pdf")).to_have_attribute("aria-selected", "true")
        expect(page.locator("#e34-frames")).to_be_visible()
        assert _marked(frame) == NOTHING

        # frame to host, by Ctrl+Tab: the field aimed at in « beta » (a text field, not a
        # drop-down list whose open list would take the keys) ...
        _aim(frame, "nom")
        page.keyboard.press("Control+Tab")
        expect(_tab(page, "alpha.pdf")).to_have_attribute("aria-selected", "true")
        expect(page.locator("#e34-frames")).to_be_hidden()
        # ... and « alpha » shown has nothing aimed at
        assert _marked(page) == NOTHING

        # back to « beta »: not settled by the recette, printed only
        page.keyboard.press("Control+Tab")
        expect(_tab(page, "beta.pdf")).to_have_attribute("aria-selected", "true")
        port = next(t["port"] for t in _tabs(page) if t["name"] == "beta.pdf")
        print("back to beta.pdf, shown as aimed at:", _marked(_frame(page, port)))
