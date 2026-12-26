"""The pywebview bridge reaches the contract functions and nothing else (B10, whole category)."""

from __future__ import annotations

import threading
import uuid

import pytest
import webview
from webview import util

import app.window as appwin

# Read-only targets only: under a regression the call must not damage the test process.
OUTSIDE = [
    "_calls", "_window", "__class__", "__init__", "__setattr__", "__dir__", "__getattribute__",
    "__class__.__subclasses__", "pick_files.__globals__.keys", "pick_files.__self__",
    "pick_files._fn", "pick_files.__call__", "pick_files.__class__", "pick_save_path.__init__",
    "pick_files.__func__.__builtins__.copy",
]


@pytest.fixture
def window(monkeypatch):
    captured = {}
    monkeypatch.setattr(appwin, "_preload_window_platform", lambda: None)  # no .NET in a test without the real window (step 32)
    monkeypatch.setattr(appwin.webview, "start",
                        lambda **_k: captured.setdefault("w", webview.windows[-1]))
    # a window of its own: a PurePDF open on this PC would take the launch over
    address = appwin.instance_address() + "-" + uuid.uuid4().hex
    monkeypatch.setattr(appwin, "instance_address", lambda: address)
    appwin.run()
    win = captured["w"]
    yield win
    if win in webview.windows:
        webview.windows.remove(win)


def test_names_outside_the_contract_call_nothing(window, monkeypatch):
    replies = []
    got = threading.Event()
    monkeypatch.setattr(window, "evaluate_js", lambda s, *a, **k: (replies.append(s), got.set()))
    for name in OUTSIDE:
        util.js_bridge_call(window, name, [], "id")
    assert not got.wait(1), replies


def test_page_stubs_are_the_contract_only(window):
    # step 19 adds close_window (the closing question asked by the page), step 31
    # restart_engine (« Fermer de force »: a new child of the engine), step 34 open_tab,
    # close_tab (a child per tab of the page) and real_path (the file a path names), version 1.34
    # toggle_full_screen (F11), 2026-12-26 the buttons of the full screen: is_full_screen,
    # minimize_window, ask_close (the closing asked as by the cross), nothing else
    assert sorted(window._functions) == ["ask_close", "close_tab", "close_window", "is_full_screen",
                                         "minimize_window", "open_tab", "pick_files",
                                         "pick_save_path", "real_path",
                                         "restart_engine", "toggle_full_screen"]
    assert dir(window._js_api) == []
    for name in OUTSIDE:
        target = window._js_api
        with pytest.raises(AttributeError):
            for part in name.split("."):
                target = getattr(target, part)


def test_contract_functions_open_the_dialogs(window, monkeypatch):
    calls = []
    monkeypatch.setattr(window, "create_file_dialog",
                        lambda kind, **kw: calls.append((kind, kw)) or ["C:/x/a.pdf"])
    assert window._functions["pick_files"](".pdf", False) == "C:/x/a.pdf"
    assert window._functions["pick_save_path"]("b.pdf") == "C:/x/a.pdf"
    assert window._js_api.pick_files(".pdf", True) == ["C:/x/a.pdf"]
    assert [c[0] for c in calls] == [webview.FileDialog.OPEN, webview.FileDialog.SAVE,
                                     webview.FileDialog.OPEN]
    assert calls[1][1]["save_filename"] == "b.pdf"
