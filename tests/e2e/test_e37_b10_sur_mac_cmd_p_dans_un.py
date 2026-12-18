"""Step 37, recipe points 2 and 7 (Cmd+P, « imprimer », « onglets »), validator t2: on a Mac, Cmd+P in a
second tab prints nothing.

Defect: the tabs of step 34 are iframes of the page of the window (onglets.js). In the window of
pywebview on macOS (pywebview 6.2.1, pinned in requirements/mac.txt), a WKWebView prints only through
the bridge that pywebview puts in the main frame (webview/js/customize.js, platform "cocoa":
``window.print`` posts 'print' to ``browserDelegate``, cocoa.py runs ``print_webview``); pywebview
injects it by ``evaluateJavaScript`` of the web view, in the main frame only. In an iframe,
``window.print()`` is the one of WebKit, which a WKWebView without the private printing method of
its UI delegate ignores (that is why pywebview replaces it). print.js (step 17) calls the
``window.print()`` of its own frame, and onglets.js relays no print to the host: Cmd+P (or
« Imprimer ») in any tab but the first does nothing on the friend's Mac. On Windows (WebView2), the
print of an iframe opens the dialog by itself.

The test drives the tabs without a real window: the page of the window is served by a child of the
engine (app.window._Engine), its native API is the contract of app/window.py (open_tab, close_tab,
pick_files...) answered by Python through expose_function, every tab a child of its own
(app.window._Tabs.open). The main frame gets the print of pywebview's cocoa platform, the frames
keep their own (customize.js is not injected there). The page is a Mac page (navigator.platform).

Expected: Cmd+P in the second tab reaches the print of the window: the bridge of the main frame, or
any call of the native API (any fix that prints the tab passes).
Not confirmed on a real Mac (none here): deduced from the code of pywebview 6.2.1 that the kit ships.
"""

from __future__ import annotations

import time
from pathlib import Path

import pymupdf
import pytest

import app.window as appwin

MAC = "Object.defineProperty(Navigator.prototype, 'platform', { get: () => 'MacIntel' });"
# The main frame only, as pywebview does: its native API (the contract of app/window.py, every other
# name recorded as a call) and the print of customize.js on the platform "cocoa".
WINDOW = """
if (window.top === window) {
  window.__e37_bridge = [];
  window.__e37_calls = [];
  const known = {
    open_tab: () => window.e37_open_tab(),
    close_tab: (t) => window.e37_close_tab(t || null),
    pick_files: () => Promise.resolve(null),
    pick_save_path: () => Promise.resolve(null),
    real_path: (p) => window.e37_real(p),
    close_window: () => Promise.resolve(true),
    restart_engine: () => Promise.reject(new Error('not in this test')),
  };
  const api = new Proxy(known, { get(target, name) {
    if (typeof name !== 'string') return target[name];
    return (...args) => { window.__e37_calls.push(name); return name in target ? target[name](...args) : Promise.resolve(null); };
  } });
  window.pywebview = { api };
  // webview/js/customize.js, platform "cocoa": window.webkit.messageHandlers.browserDelegate.postMessage('print')
  window.print = function () { window.__e37_bridge.push('print'); };
} else {
  // the print of WebKit in an iframe, counted (a WKWebView does nothing with it)
  const own = window.print.bind(window);
  window.__e37_frame_prints = 0;
  window.print = function () { window.__e37_frame_prints += 1; return own(); };
}
"""


def _pdf(path: Path, word: str) -> Path:
    doc = pymupdf.open()
    for i in range(2):
        doc.new_page().insert_text((72, 100), f"{word} page {i + 1}", fontsize=14)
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
        context.add_init_script(MAC)
        context.add_init_script(WINDOW)
        context.expose_function("e37_open_tab", lambda: pool.open())
        context.expose_function("e37_close_tab", lambda t: pool.close(t))
        context.expose_function("e37_real", lambda p: appwin.real_path(p))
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
                    if frame.evaluate("!!(window.Editor && Editor.state && Editor.state.doc && Editor.mac)"):
                        return frame
                except Exception:  # noqa: BLE001 - a frame still loading
                    pass
        page.wait_for_timeout(150)
    raise AssertionError("no frame for the second tab")


@pytest.mark.xfail(strict=True, reason="B10 deferred (step 37, minor): a tab is an iframe of another origin, "
                                       "its print needs a relay to the main frame; on a Mac, print from the first tab")
def test_cmd_p_in_a_second_tab_reaches_the_print_of_the_mac_window(window_page, tmp_path):
    page = window_page
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "logiciel.pdf", "logiciel")))
    _wait_tabs(page, 1)
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "troisieme.pdf", "troisieme")))
    tabs = _wait_tabs(page, 2)
    assert tabs[1]["active"]
    frame = _frame(page, tabs[1]["port"])
    frame.wait_for_function("document.querySelector('#page-image') && document.querySelector('#page-image').complete")
    page.evaluate("window.__e37_calls = []")

    frame.locator("#viewer").click(position={"x": 20, "y": 20})
    page.keyboard.press("Meta+p")
    # print.js prepares its view, then prints: wait for a print of the frame or of the window
    started = "() => window.__e37_frame_prints"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if frame.evaluate(started) or page.evaluate("window.__e37_bridge.length"):
            break
        page.wait_for_timeout(150)
    page.wait_for_timeout(1000)
    assert frame.evaluate(started) or page.evaluate("window.__e37_bridge.length"), \
        "Cmd+P started no print at all in 15 s"
    bridge = page.evaluate("window.__e37_bridge")
    calls = page.evaluate("window.__e37_calls")
    assert bridge or [c for c in calls if c not in ("real_path",)], (
        f"Cmd+P in the second tab reached neither the print bridge of the window ({bridge}) nor a "
        f"native call ({calls}): only the window.print() of the iframe, which a WKWebView ignores")
