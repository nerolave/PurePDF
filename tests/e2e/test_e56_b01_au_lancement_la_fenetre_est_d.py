"""Step 56, validator t1 (ergonomics), recette 56 point 9: « Au lancement, la page n'est jamais peinte avec
un autre accent ou un autre fond que ceux gardés : [...] pas d'éclair de graphite avant un autre fond ».

app.css hides <body> until data-fond and data-fond-clair are on <html>, but <html> itself (class
« app ») keeps `background:var(--bg)`: as soon as core.js has set data-theme from preferences.json,
and before options.js has read /api/options, the whole window (the canvas, painted from the root
element) is filled with the default background of the theme (« Graphite » in the dark theme,
« Papier » in the light one), then turns to the background kept.

The test keeps « Noir profond » (dark) or « Lin » (light) in options.json, records at every frame the
background the root element paints, and expects no frame with a theme set to paint an opaque
background other than the kept one (a transparent root, as before data-theme, is not counted). Without
any delay the default background was seen on 5 to 6 frames (about 100 ms) in both themes; the answer of
/api/options is held 400 ms here (a busy engine at a slow start) so that the race does not depend on
the load of the machine: core.js asks the theme first either way.
"""

from __future__ import annotations

import json

import pytest

import test_e56_options_page as opt
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

WATCH = """
window.__e56bg = [];
(() => {
  const frame = () => {
    const html = document.documentElement;
    if (html.dataset.theme) {
      window.__e56bg.push({ t: performance.now(), theme: html.dataset.theme, fond: html.dataset.fond || '',
                            fondClair: html.dataset.fondClair || '', bg: getComputedStyle(html).backgroundColor });
    }
    if (performance.now() < 8000) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
})();
"""


@pytest.mark.parametrize("theme, kept, painted", [
    ("sombre", {"accent": "rose", "fond": "noir-profond", "fond_clair": "papier"}, "rgb(5, 5, 6)"),
    ("clair", {"accent": "rose", "fond": "graphite", "fond_clair": "lin"}, "rgb(235, 229, 214)"),
])
def test_the_window_is_never_filled_with_the_default_background_first(browser, server, theme, kept, painted):
    folder = opt.folder()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "preferences.json").write_text(json.dumps({"theme": theme}), encoding="utf-8")
    (folder / "options.json").write_text(json.dumps(kept), encoding="utf-8")
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.add_init_script(WATCH)
    try:
        page = context.new_page()

        def slow(route):
            page.wait_for_timeout(400)
            route.continue_()

        page.route("**/api/options", slow)
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.wait_for_function("(f) => getComputedStyle(document.documentElement).backgroundColor === f", arg=painted)
        page.wait_for_timeout(300)
        records = page.evaluate("window.__e56bg")
    finally:
        context.close()
    # precondition: frames were recorded with the theme set, and the kept background was reached
    assert records and records[-1]["bg"] == painted, records[-3:]
    other = [r for r in records if r["bg"] not in (painted, "rgba(0, 0, 0, 0)")]
    assert not other, (f"{len(other)} frames of {len(records)} paint the window with {other[0]['bg']} "
                       f"(theme {other[0]['theme']}, data-fond {other[0]['fond']!r}, data-fond-clair "
                       f"{other[0]['fondClair']!r}) before the kept {painted}")
