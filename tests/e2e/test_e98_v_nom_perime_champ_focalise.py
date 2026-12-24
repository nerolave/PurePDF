"""Step 98, recette point 2: a name written with Entrée keeps the focus in its field; renamed then in
another tab, the field of the first one goes on showing the old name (nothing is being typed there)."""

from __future__ import annotations

import pytest

from test_e56_onglets import _frame, _pdf, _wait_tabs, window_page  # noqa: F401 - the window and its tabs


@pytest.mark.parametrize("field, key", [("annot-name-yellow", "names"), ("annot-author", "author")])
def test_a_field_that_only_keeps_the_focus_follows_the_other_tab(window_page, tmp_path, field, key):
    page = window_page
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "un.pdf", "un")))
    _wait_tabs(page, 1)
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "deux.pdf", "deux")))
    port = next(t["port"] for t in _wait_tabs(page, 2) if t["kind"] == "frame")
    tab = _frame(page, port)
    tab.locator("#rail button[data-task=annoter]").click()
    tab.locator(".annot-names summary").click()
    tab.locator("#" + field).fill("Premier")
    tab.locator("#" + field).press("Enter")
    page.wait_for_function("(id) => document.getElementById(id).value === 'Premier'", arg=field)
    # the other tab (the window itself) writes a second name
    page.evaluate("""(id) => { const f = document.getElementById(id);
        f.value = 'Second'; f.dispatchEvent(new Event('change', {bubbles: true})); }""", field)
    for _ in range(40):
        kept = tab.evaluate("Editor.api('/api/annoter/settings')")
        if (kept["author"] if key == "author" else kept["names"].get("yellow")) == "Second":
            break
        page.wait_for_timeout(100)
    else:
        raise RuntimeError("precondition: the second name is kept")
    page.wait_for_timeout(1500)   # the first tab reads the new settings
    assert tab.evaluate("(id) => document.getElementById(id).value", field) == "Second"
