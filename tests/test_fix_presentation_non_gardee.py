"""A window closed during « Présentation » is kept as it was before it; F11 is kept full screen.

The real ``run`` of app/window.py on a form of the test (no window, no .NET): the page calls
toggle_full_screen as presentation.js and plein_ecran.js do, then the window is closed.
"""

from __future__ import annotations

import json
import types

import pytest


@pytest.fixture
def _preferences_file(tmp_path, monkeypatch):
    """The store of the test, never the one of the human."""
    path = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(path))
    return path


class _Form:
    """What app/window.py reads of the form of pywebview (winforms.py)."""

    def __init__(self, state: str):
        def box(x, y, w, h):
            return types.SimpleNamespace(X=x, Y=y, Width=w, Height=h)

        self.normal, self.large = box(100, 60, 1280, 860), box(-8, -8, 1936, 1168)
        self.WindowState = state
        self.Bounds = self.normal if state == "Normal" else self.large
        self.RestoreBounds = self.normal
        self.is_fullscreen = False

    def toggle(self):
        if not self.is_fullscreen:
            self.old_location = self.old_size = self.Bounds
            self.before, self.WindowState = self.WindowState, "Maximized"
        else:
            self.WindowState = self.before
        self.is_fullscreen = not self.is_fullscreen


def _closed_after(monkeypatch, preferences_file, state: str, calls: list) -> dict:
    import webview

    import app.window as appwin

    seen = {}

    def fake_start(**_kwargs):
        window = webview.windows[-1]
        try:
            form = window.native = _Form(state)
            monkeypatch.setattr(window, "toggle_fullscreen", form.toggle)
            monkeypatch.setattr(window, "destroy", lambda: None)
            for args in calls:
                window._functions["toggle_full_screen"](*args)
            seen["full"] = window._functions["is_full_screen"]()
            window._functions["close_window"]()    # allowed: the closing asks the page nothing
            window.events.closing.set()
        finally:
            webview.windows.remove(window)

    monkeypatch.setattr(appwin, "_preload_window_platform", lambda: None)  # no .NET in a test without the real window (step 32)
    monkeypatch.setattr(appwin, "update_after_closing", lambda: False)
    monkeypatch.setattr(appwin.webview, "start", fake_start)
    appwin.run()
    kept = json.loads((preferences_file.parent / "fenetre.json").read_text(encoding="utf-8"))["fenetre"]
    return {"full": seen["full"], **kept}


NORMAL = {"x": 100, "y": 60, "largeur": 1280, "hauteur": 860}


@pytest.mark.parametrize("state, kept", [("Normal", "normale"), ("Maximized", "agrandie")])
def test_the_full_screen_of_the_presentation_is_not_kept(monkeypatch, _preferences_file, state, kept):
    got = _closed_after(monkeypatch, _preferences_file, state, [("presentation",)])
    assert got == {"full": True, **NORMAL, "etat": kept}


@pytest.mark.parametrize("calls", [[()], [(None,)], [("presentation",), (), ()]])
def test_the_full_screen_of_f11_is_kept(monkeypatch, _preferences_file, calls):
    got = _closed_after(monkeypatch, _preferences_file, "Normal", calls)
    assert got == {"full": True, **NORMAL, "etat": "plein_ecran"}


def test_a_presentation_left_leaves_the_window_as_it_is(monkeypatch, _preferences_file):
    got = _closed_after(monkeypatch, _preferences_file, "Normal", [("presentation",), ()])
    assert got == {"full": False, **NORMAL, "etat": "normale"}
