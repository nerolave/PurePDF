"""Step 56, recette 56 point 3: a choice of « Options » applies in every open tab, without a write of
the tabs that receive it.

The tabs of step 34 are iframes of the page of the window, each served by a child of its own
(onglets.js). The test drives them without a real window, as tests/e2e/test_e37_b10_sur_mac_cmd_p_dans_un.py
does: the page of the window is served by a child of the engine (app.window._Engine), its native API is
the contract of app/window.py answered by Python through expose_function, every tab a child of its own
(app.window._Tabs.open). EDITEUR_PDF_PREFERENCES (a folder of the test) is inherited by every child.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pymupdf
import pytest

import app.window as appwin
from options_fenetre import fenetre, fermer, ouvrir
import test_e56_options_page as opt

WINDOW = """
if (window.top === window) {
  const known = {
    open_tab: () => window.e56_open_tab(),
    close_tab: (t) => window.e56_close_tab(t || null),
    pick_files: () => Promise.resolve(null),
    pick_save_path: () => Promise.resolve(null),
    real_path: (p) => window.e56_real(p),
    close_window: () => Promise.resolve(true),
    restart_engine: () => Promise.reject(new Error('not in this test')),
  };
  const api = new Proxy(known, { get(target, name) {
    if (typeof name !== 'string') return target[name];
    return (...args) => name in target ? target[name](...args) : Promise.resolve(null);
  } });
  window.pywebview = { api };
}
"""
# every PUT of /api/options a page sends, counted in that page (the host and each frame)
COUNT_WRITES = """
window.__e56_puts = 0;
const e56Fetch = window.fetch;
window.fetch = function (url, init) {
  if (String(url).includes('/api/options') && init && init.method === 'PUT') window.__e56_puts += 1;
  return e56Fetch.apply(this, arguments);
};
"""


def _pdf(path: Path, word: str) -> Path:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), f"{word} page 1", fontsize=14)
    doc.save(path)
    return path


@pytest.fixture
def window_page(browser, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first = appwin._Engine()
    first.launch()
    pool = appwin._Tabs(first)
    context = None
    try:
        first.wait_ready()
        pool.learn(first)
        context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        context.add_init_script(WINDOW)
        context.add_init_script(COUNT_WRITES)
        context.expose_function("e56_open_tab", lambda: pool.open())
        context.expose_function("e56_close_tab", lambda t: pool.close(t))
        context.expose_function("e56_real", lambda p: appwin.real_path(p))
        page = context.new_page()
        page.set_default_timeout(20000)
        page.goto(first.address())
        page.wait_for_function("window.Editor && Editor.ready && Editor.tabs")
        yield page
    finally:
        if context is not None:
            context.close()
        pool.stop()


def _wait_tabs(page, count):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        tabs = page.evaluate("Editor.tabs.list()")
        if len(tabs) == count and all(t["open"] for t in tabs):
            return tabs
        page.wait_for_timeout(150)
    raise AssertionError(page.evaluate("Editor.tabs.list()"))


def _frame(page, port):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        for frame in page.frames:
            if frame.url.startswith(f"http://127.0.0.1:{port}/"):
                try:
                    if frame.evaluate("!!(window.Editor && Editor.state && Editor.state.doc && "
                                      "document.documentElement.dataset.fond && "
                                      "document.documentElement.dataset.fondClair)"):
                        return frame
                except Exception:  # noqa: BLE001 - a frame still loading
                    pass
        page.wait_for_timeout(150)
    raise AssertionError(f"no frame for the tab of port {port}")


LOOK = opt.ATTRS


def _wait_look(target, look, timeout=10.0):
    deadline = time.monotonic() + timeout
    while target.evaluate(LOOK) != look:
        assert time.monotonic() < deadline, f"look {target.evaluate(LOOK)}, {look} expected"
        time.sleep(0.05)


def test_a_choice_applies_in_every_tab_and_only_its_tab_writes(window_page, tmp_path):
    page = window_page
    opt.set_theme(page, "sombre")
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "alpha.pdf", "alpha")))
    _wait_tabs(page, 1)
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "beta.pdf", "beta")))
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "gamma.pdf", "gamma")))
    tabs = _wait_tabs(page, 3)
    frames = [_frame(page, t["port"]) for t in tabs if t["kind"] == "frame"]
    assert len(frames) == 2
    for target in [page, *frames]:
        _wait_look(target, ["bleu-electrique", "graphite", "papier"])
        assert target.evaluate("document.documentElement.dataset.theme") == "sombre"

    # a choice in the host (the first tab): every frame takes it, none writes
    page.evaluate("Editor.tabs.activate(0)")
    opt.open_view(page)
    opt.radio(page, "Couleur d'accent", "Rose").check()
    for target in frames:
        _wait_look(target, ["rose", "graphite", "papier"])
        assert opt.colours(target, ["--accent"])["--accent"] == "rgb(255, 79, 154)"
    opt.wait_stored({"accent": "rose", "fond": "graphite", "fond_clair": "papier"})

    fermer(page)   # a window: the tab bar is out of reach while it is open
    # a choice in a frame (the last tab): the host and the other frame take it, only that frame writes
    page.evaluate("Editor.tabs.activate(2)")
    last = frames[-1]
    ouvrir(last).get_by_role("radiogroup", name="Fond du mode sombre") \
        .get_by_role("radio", name="Ardoise", exact=True).check()
    for target in [page, frames[0]]:
        _wait_look(target, ["rose", "ardoise", "papier"])
    assert opt.colours(frames[0], ["--bg"])["--bg"] == "rgb(14, 20, 24)"
    opt.wait_stored({"accent": "rose", "fond": "ardoise", "fond_clair": "papier"})

    # the background of the light theme, chosen in the other frame: relayed alone, the dark one stays
    page.evaluate("Editor.tabs.activate(1)")
    middle = frames[0]
    ouvrir(middle)
    # step 59: the light row shows in the light theme, chosen in the view and left again
    theme = fenetre(middle).get_by_role("radiogroup", name="Thème")
    theme.get_by_role("radio", name="Clair", exact=True).check()
    fenetre(middle).get_by_role("radiogroup", name="Fond du mode clair") \
        .get_by_role("radio", name="Lin", exact=True).check()
    theme.get_by_role("radio", name="Sombre", exact=True).check()
    for target in [page, last]:
        _wait_look(target, ["rose", "ardoise", "lin"])
        target.wait_for_function("document.documentElement.dataset.theme === 'sombre'")
        assert opt.colours(target, ["--bg"])["--bg"] == "rgb(14, 20, 24)"   # still dark: Ardoise
    opt.wait_stored({"accent": "rose", "fond": "ardoise", "fond_clair": "lin"})
    page.wait_for_timeout(600)   # past the next state of every tab (onglets.js, every 500 ms)
    assert page.evaluate("window.__e56_puts") == 1
    assert middle.evaluate("window.__e56_puts") == 1
    assert last.evaluate("window.__e56_puts") == 1
    assert json.loads((opt.folder() / "options.json").read_text(encoding="utf-8")) == \
        {"accent": "rose", "fond": "ardoise", "fond_clair": "lin"}
