"""A PDF given to the open window keeps the window as it is (2026-12-11).

A later launch (a PDF opened from the Explorer while the editor is open) hands its file to the
window, which comes in front (_bring_forward of app/window.py). It used to restore the window
(pywebview restore, then ShowWindow SW_RESTORE): a maximized or full screen window went back to
its windowed size. Now only a minimized window is restored (Windows gives it back as it was,
maximized included); any other comes in front as it is.
"""

from __future__ import annotations

import ctypes
import sys

import pytest

from app import window as W

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the calls of Windows")


class _Handle:
    def ToInt64(self):
        return 4242


class _Native:
    Handle = _Handle()


class _Window:
    def __init__(self):
        self.native = _Native()
        self.restored = 0

    def restore(self):
        self.restored += 1


@pytest.fixture
def user32(monkeypatch):
    calls = []
    state = {"iconic": 0}
    fake = type("U", (), {})()
    fake.IsIconic = lambda h: (calls.append(("IsIconic", h)), state["iconic"])[1]
    fake.ShowWindow = lambda h, cmd: calls.append(("ShowWindow", h, cmd)) or 1
    fake.SetForegroundWindow = lambda h: calls.append(("SetForegroundWindow", h)) or 1
    monkeypatch.setattr(ctypes, "windll", type("D", (), {"user32": fake})())
    return calls, state


def test_a_maximized_or_full_screen_window_only_comes_in_front(user32):
    calls, state = user32
    win = _Window()
    W._bring_forward(win)
    assert win.restored == 0, "pywebview restore takes the window out of maximized"
    assert not [c for c in calls if c[0] == "ShowWindow"], calls
    assert ("SetForegroundWindow", 4242) in calls


def test_a_minimized_window_is_given_back_as_it_was(user32):
    calls, state = user32
    state["iconic"] = 1
    win = _Window()
    W._bring_forward(win)
    assert ("ShowWindow", 4242, 9) in calls  # SW_RESTORE: back to maximized when it was
    assert ("SetForegroundWindow", 4242) in calls
    assert win.restored == 0
