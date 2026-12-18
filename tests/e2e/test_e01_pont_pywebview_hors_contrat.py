"""Defect: the pywebview bridge gives the page more than the contract.

`app.window.run()` stores the pywebview Window on the js_api object (`api._window = window`).
pywebview resolves the name sent by the page with getattr, dot by dot, underscores included
(`webview.util.js_bridge_call`), so page JavaScript can reach the Window and anything below it,
not only `pick_files` and `pick_save_path`.

Expected: a name outside the contract sent through the bridge calls nothing.
The test builds the window exactly as `run()` does (only `webview.start` is replaced, so no
window opens), then dispatches a harmless read-only name below `_window` through the real
`js_bridge_call`, and watches the reply that pywebview sends back to the page.
"""

from __future__ import annotations

import threading

import webview
from webview import util

import app.window as appwin

OUTSIDE_CONTRACT = "_window.events.loaded.is_set"


def _build_window(monkeypatch):
    """Run app.window.run() up to webview.start and hand back the window it created."""
    captured = {}

    def fake_start(**_kwargs):
        captured["window"] = webview.windows[-1]

    monkeypatch.setattr(appwin, "_preload_window_platform", lambda: None)  # no .NET in a test without the real window (step 32)
    monkeypatch.setattr(appwin.webview, "start", fake_start)
    appwin.run()
    window = captured["window"]
    replies = []
    got = threading.Event()

    def record(script, *args, **kwargs):
        replies.append(script)
        got.set()

    monkeypatch.setattr(window, "evaluate_js", record)
    return window, replies, got


def test_bridge_refuses_names_outside_the_contract(monkeypatch):
    window, replies, got = _build_window(monkeypatch)
    try:
        # Precondition, apart from the defect: the js_api is the NativeApi of run(), and the
        # reply recorder sees a call that pywebview really makes (an exposed function).
        assert isinstance(window._js_api, appwin.NativeApi)
        assert callable(window._js_api.pick_files) and callable(window._js_api.pick_save_path)
        window._functions["probe_ping"] = lambda: "pong"
        util.js_bridge_call(window, "probe_ping", [], "id-ping")
        assert got.wait(10), "the recorder saw no reply from an exposed function"
        assert "pong" in replies[-1]
        replies.clear()
        got.clear()

        util.js_bridge_call(window, OUTSIDE_CONTRACT, [], "id-outside")
        called = got.wait(3)
        assert not called, (
            f"the bridge ran {OUTSIDE_CONTRACT!r}, outside the contract, and replied: {replies}"
        )
    finally:
        if window in webview.windows:
            webview.windows.remove(window)
