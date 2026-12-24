"""Step 98, recette point 2: the name given to a colour of the highlighter, or the author, changed in one
tab, shows in the others.

In the first two tests, two pages of the same server stand for two tabs (the same file of preferences) and
the test carries the mark data-e58 that onglets.js relays; the last one has the real tabs of the window,
one engine each, in Chromium (the fixture of test_e56_onglets.py)."""

from __future__ import annotations

from playwright.sync_api import expect

from test_e56_onglets import _frame, _pdf, _wait_tabs, window_page  # noqa: F401 - the window and its tabs


def _names(page, ui):
    ui.open_task(page, "Annoter")
    box = page.locator(".annot-names")
    if box.get_attribute("open") is None:
        box.locator("summary").click()
    return box


def _relay(one, other):
    mark = one.evaluate("document.documentElement.dataset.e58 || ''")
    assert mark, "the first tab did not tell the others"
    other.evaluate("(m) => { document.documentElement.dataset.e58 = m; }", mark)


def test_a_colour_renamed_and_the_author_follow_in_the_other_tab(make_page, server, ui):
    one, other = make_page(server), make_page(server)
    first, second = _names(one, ui), _names(other, ui)
    expect(second.locator("#annot-name-yellow")).to_have_value("À retenir")
    first.locator("#annot-name-yellow").fill("Important")
    with one.expect_response(lambda r: r.url.endswith("/api/annoter/settings") and r.request.method == "PUT"):
        first.locator("#annot-name-yellow").press("Enter")
    one.wait_for_function("document.documentElement.dataset.e58")
    _relay(one, other)
    expect(second.locator("#annot-name-yellow")).to_have_value("Important")
    first.locator("#annot-author").fill("Camille")
    before = one.evaluate("document.documentElement.dataset.e58")
    first.locator("#annot-author").press("Enter")
    one.wait_for_function("(m) => document.documentElement.dataset.e58 !== m", arg=before)
    _relay(one, other)
    expect(second.locator("#annot-author")).to_have_value("Camille")


def test_a_name_being_typed_in_the_other_tab_is_left_alone(make_page, server, ui):
    one, other = make_page(server), make_page(server)
    first, second = _names(one, ui), _names(other, ui)
    second.locator("#annot-name-yellow").fill("En cours de frap")
    first.locator("#annot-name-yellow").fill("Important")
    first.locator("#annot-name-yellow").press("Enter")
    one.wait_for_function("document.documentElement.dataset.e58")
    with other.expect_response(lambda r: r.url.endswith("/api/annoter/settings")):
        _relay(one, other)
    other.wait_for_timeout(200)
    expect(second.locator("#annot-name-yellow")).to_have_value("En cours de frap")


def test_the_tabs_of_the_window(window_page, tmp_path):
    page = window_page
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "un.pdf", "un")))
    _wait_tabs(page, 1)
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "deux.pdf", "deux")))
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "trois.pdf", "trois")))
    frames = [_frame(page, t["port"]) for t in _wait_tabs(page, 3) if t["kind"] == "frame"]
    rename = """(v) => { const f = document.getElementById('annot-name-pink');
        f.value = v; f.dispatchEvent(new Event('change', {bubbles: true})); }"""
    shown = "(v) => document.getElementById('annot-name-pink').value === v"
    frames[0].evaluate(rename, "Urgent")    # from a tab to the window and to the other tab
    for target in (page, *frames):
        target.wait_for_function(shown, arg="Urgent")
    page.evaluate(rename, "Plus tard")      # from the window to its tabs
    for target in frames:
        target.wait_for_function(shown, arg="Plus tard")
