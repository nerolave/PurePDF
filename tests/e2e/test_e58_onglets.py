"""Step 58, recette point 9: a setting changed in one tab applies in every open tab, without a reload.

The tabs of step 34 driven without a real window, by the fixture of tests/e2e/test_e56_onglets.py: the
page of the window served by a child of the engine, every tab a child of its own, all on the folder of
the preferences of the test. A change in a tab sets data-e58 of its page, relayed by onglets.js as the
look of step 56; every other tab reads the settings again.
"""

from __future__ import annotations

import time

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e56_onglets import _frame, _pdf, _wait_tabs, window_page  # noqa: F401 - window_page: the fixture


def _wait(target, script, timeout=15.0):
    deadline = time.monotonic() + timeout
    while not target.evaluate(script):
        assert time.monotonic() < deadline, f"never true in {target.url}: {script}"
        time.sleep(0.05)


def _view(target):
    target.locator("#btn-options").click()
    return target.locator("#panel-slot")


def test_a_setting_changed_in_a_tab_applies_in_every_tab(window_page, tmp_path):
    page = window_page
    page.on("dialog", lambda d: d.accept())
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "alpha.pdf", "alpha")))
    _wait_tabs(page, 1)
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "beta.pdf", "beta")))
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "gamma.pdf", "gamma")))
    tabs = _wait_tabs(page, 3)
    frames = [_frame(page, t["port"]) for t in tabs if t["kind"] == "frame"]
    assert len(frames) == 2
    for frame in frames:
        frame.page.on("dialog", lambda d: d.accept())

    # in the host: every frame follows
    page.evaluate("Editor.tabs.activate(0)")
    _view(page).get_by_role("checkbox", name="Choisir les pages à imprimer").uncheck()
    for frame in frames:
        _wait(frame, "Editor.reglage('demander_portee') === false")

    # in the last frame, the view of the middle one open: the host and the middle one follow
    page.evaluate("Editor.tabs.activate(1)")
    middle = _view(frames[0])
    page.evaluate("Editor.tabs.activate(2)")
    _view(frames[1]).get_by_role("combobox", name="Zoom à l'ouverture").select_option(label="Page entière")
    for target in (page, frames[0]):
        _wait(target, "Editor.reglage('zoom_ouverture') === 'page'")
    _wait(frames[0], "document.querySelector('#panel-slot #e58-zoom').value === 'page'")
    assert middle.get_by_role("combobox", name="Zoom à l'ouverture").input_value() == "page"

    # « Garder les fichiers récents » unticked in the host: the view of the middle tab follows
    assert middle.get_by_role("checkbox", name="Garder les fichiers récents").is_checked()
    page.evaluate("Editor.tabs.activate(0)")
    page.locator("#panel-slot").get_by_role("checkbox", name="Garder les fichiers récents").uncheck()
    _wait(frames[0], "!document.getElementById('e58-recents-keep').checked")
