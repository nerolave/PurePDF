"""Step 56, recette 56 point 9: at the launch, the page is never painted with another accent or another
background than the ones kept.

options.json holds « Rose », « Nuit bleutée » and « Lin », preferences.json the theme. A script set before
the page (add_init_script) records the state of the page at every change of the document
(MutationObserver, before the next paint) and at every frame (requestAnimationFrame): whether the
body is visible (app.css applied, which blocks the rendering until then), the theme, and the --accent and --bg the page computes. No record may show a
visible body with another accent or background than the kept ones, in either theme. When
/api/options never answers, the page still shows with the defaults (app.css, after 1.5 s), in either
theme.
"""

from __future__ import annotations

import json
import time

import pytest

import test_e56_options_page as opt

WATCH = """
window.__e56 = [];
(() => {
  const record = (why) => {
    const html = document.documentElement, body = document.body;
    if (!body) return;
    const root = getComputedStyle(html);
    window.__e56.push({ why, t: performance.now(), theme: html.dataset.theme || '',
      fond: html.dataset.fond || '', fondClair: html.dataset.fondClair || '',
      // app.css is a stylesheet of the head, which blocks the rendering: nothing is painted before it
      // applies (body{overflow:hidden} is its mark), so only those states can be seen
      visible: getComputedStyle(body).overflow === 'hidden' && getComputedStyle(body).visibility === 'visible',
      accent: root.getPropertyValue('--accent').trim(), bg: root.getPropertyValue('--bg').trim() });
  };
  new MutationObserver(() => record('dom')).observe(document, { attributes: true, childList: true, subtree: true });
  const frame = () => { record('frame'); if (performance.now() < 8000) requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
})();
"""


def _context(browser):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    context.add_init_script(WATCH)
    return context


def _keep(theme, options):
    folder = opt.folder()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "preferences.json").write_text(json.dumps({"theme": theme}), encoding="utf-8")
    if options is not None:
        (folder / "options.json").write_text(json.dumps(options), encoding="utf-8")


def test_the_dark_page_is_never_painted_before_the_kept_accent_and_background(browser, server):
    _keep("sombre", {"accent": "rose", "fond": "nuit-bleutee", "fond_clair": "lin"})
    context = _context(browser)
    try:
        page = context.new_page()
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")
        page.wait_for_function("document.documentElement.dataset.fond === 'nuit-bleutee'")
        page.wait_for_function("window.__e56.filter((r) => r.visible).length > 5")
        records = page.evaluate("window.__e56")
    finally:
        context.close()
    shown = [r for r in records if r["visible"]]
    assert shown, "the page never showed"
    wrong = [r for r in shown if (r["theme"], r["accent"], r["bg"]) != ("sombre", "#ff4f9a", "#0b1020")]
    assert not wrong, f"{len(wrong)} visible states with another look, first: {wrong[:3]}"
    # the records saw the page before it showed: hidden while the look was not there
    hidden = [r for r in records if not r["visible"]]
    assert hidden and hidden[0]["t"] < shown[0]["t"], "no record of the page before it showed"


def test_the_light_page_is_never_painted_before_the_kept_accent_and_background(browser, server):
    _keep("clair", {"accent": "rose", "fond": "nuit-bleutee", "fond_clair": "lin"})
    context = _context(browser)
    try:
        page = context.new_page()
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")
        page.wait_for_function("document.documentElement.dataset.fondClair === 'lin'")
        page.wait_for_function("window.__e56.filter((r) => r.visible).length > 5")
        records = page.evaluate("window.__e56")
    finally:
        context.close()
    shown = [r for r in records if r["visible"]]
    assert shown, "the page never showed"
    # the light variant of « Rose » on « Lin », never the blue on « Papier » of the defaults
    wrong = [r for r in shown if (r["theme"], r["accent"], r["bg"]) != ("clair", "#e0307f", "#ebe5d6")]
    assert not wrong, f"{len(wrong)} visible states with another look, first: {wrong[:3]}"
    hidden = [r for r in records if not r["visible"]]
    assert hidden and hidden[0]["t"] < shown[0]["t"], "no record of the page before it showed"


@pytest.mark.parametrize("theme, accent", [("sombre", "rgb(47, 125, 255)"), ("clair", "rgb(31, 99, 240)")])
def test_the_page_shows_even_if_the_options_never_answer(browser, server, theme, accent):
    _keep(theme, None)
    context = _context(browser)
    try:
        page = context.new_page()
        page.route("**/api/options", lambda route: None)   # never answered
        started = time.monotonic()
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
        page.wait_for_function("getComputedStyle(document.body).visibility === 'visible'", timeout=6000)
        waited = time.monotonic() - started
        assert not page.evaluate("document.documentElement.dataset.fond")
        assert not page.evaluate("document.documentElement.dataset.fondClair")
        # the defaults of the theme: those of its block .app[data-theme=...]
        assert opt.colours(page, ["--accent"])["--accent"] == accent
        assert waited < 6, waited
    finally:
        context.close()
