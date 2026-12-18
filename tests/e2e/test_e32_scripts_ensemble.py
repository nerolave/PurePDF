"""Step 32, point 9 of the recipe: the scripts of the page are asked together.

``loadModules`` (app/static/core.js) puts every script tag of ``/api/modules`` at once,
with ``async = false``: the requests leave together, the scripts run in the order of
the list. Three scripts of the test (``zz32_a.js``, ``zz32_b.js``, ``zz32_c.js``, last
in the sorted list) write their name when they run; the one in the middle is held by
``page.route``. A script that cannot load keeps the behaviour of before the step: the
same message, and the other scripts run.
"""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import expect

NAMES = ("zz32_a.js", "zz32_b.js", "zz32_c.js")


@pytest.fixture
def scripts_server(make_server, tmp_path):
    folder = tmp_path / "scripts"
    folder.mkdir()
    for name in NAMES:
        (folder / name).write_text(
            f"(window.__e32order = window.__e32order || []).push({name[:-3]!r});\n", encoding="utf-8")
    return make_server(static_dirs=(str(folder),))


def _page(browser, server, held):
    """A page of ``server`` whose request of ``zz32_b.js`` is given to ``held(route)``."""
    context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    page = context.new_page()
    page.set_default_timeout(10000)
    page.requests = []
    page.on("request", lambda request: page.requests.append(request.url))
    page.route("**/static/zz32_b.js", held)
    page.goto(server.page_url)
    return context, page


def _requested(page, name: str) -> bool:
    return any(url.endswith("/static/" + name) for url in page.requests)


def test_scripts_after_a_slow_one_are_asked_before_it_ends_and_run_in_order(browser, scripts_server):
    routes = []
    context, page = _page(browser, scripts_server, lambda route: routes.append(route))
    try:
        deadline = time.monotonic() + 10
        while not (routes and _requested(page, "zz32_c.js")) and time.monotonic() < deadline:
            page.wait_for_timeout(50)
        assert routes, "zz32_b.js was never asked"
        modules = page.evaluate("Editor.api('/api/modules')")["scripts"]
        assert list(NAMES) == modules[-3:], modules
        after = modules[modules.index("zz32_b.js") + 1:]
        # the script held in the middle does not stop the requests of the scripts after it
        assert all(_requested(page, n) for n in after), (after, page.requests)
        # what runs before the middle one ends is at most the one before it
        assert page.evaluate("window.__e32order || []") in ([], ["zz32_a"])
        routes[0].continue_()
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")
        assert page.evaluate("window.__e32order") == ["zz32_a", "zz32_b", "zz32_c"]
        # every script of the list was asked, the real ones of the page included
        assert [n for n in modules if _requested(page, n)] == modules
    finally:
        context.close()


def test_a_script_that_fails_keeps_the_message_and_the_others_run(browser, scripts_server):
    context, page = _page(browser, scripts_server, lambda route: route.abort())
    try:
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")
        expect(page.locator(".messages")).to_contain_text(
            "Une partie de PurePDF (zz32_b.js) n'a pas pu être chargée. Relancez l'application.")
        assert page.evaluate("window.__e32order") == ["zz32_a", "zz32_c"]
    finally:
        context.close()
