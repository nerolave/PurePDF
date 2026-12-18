"""Step 76: the start window (app/demarrage.py), proved without showing it.

``run`` is played with a false pywebview and a false child: when the window is asked for, its
milestones, and every way it is taken away. The drawing is read as pixels. The whole life of the
native window runs with ``_SHOW`` at 0: created, painted, closed, never visible."""

from __future__ import annotations

import contextlib
import ctypes
import json
import sys
import time
from pathlib import Path

import pytest

from app import demarrage
from app import window as appwin

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


class _Engine:
    events: list = []
    failure: Exception | None = None

    def __init__(self):
        self.current = (None, None)

    def launch(self):
        self.events.append("launch")

    def wait_ready(self):
        self.events.append("wait")
        if self.failure:
            raise self.failure

    def address(self):
        return "http://127.0.0.1:9/#token=t"

    def restart(self, _seen=None):
        return None

    def stop(self, *_a, **_k):
        self.events.append("stop")


class _Splash:
    def __init__(self, events):
        self.events = events

    def step(self, name):
        self.events.append(name)

    def close(self):
        self.events.append("close")


class _Instance:
    """No window in place, whatever runs on this PC."""

    address = "unused"

    def __init__(self, _address):
        pass

    def claim(self):
        return True

    def deliver_to(self, _take):
        pass

    def close(self):
        pass


@pytest.fixture
def played(monkeypatch):
    """``run`` with everything heavy replaced; the events in their order."""
    import webview

    events = []
    monkeypatch.setattr(_Engine, "events", events)
    monkeypatch.setattr(_Engine, "failure", None)
    monkeypatch.setattr(appwin, "_Engine", _Engine)
    monkeypatch.setattr(appwin, "_Instance", _Instance)
    monkeypatch.setattr(appwin, "take_identity", lambda: None)
    monkeypatch.setattr(appwin, "_preload_window_platform", lambda: events.append("preload"))
    monkeypatch.setattr(appwin, "_say_failure", lambda _error: events.append("message"))

    def start(**_options):
        events.append("start")
        webview.windows.remove(webview.windows[-1])

    monkeypatch.setattr(webview, "start", start)
    return events


def _watch(monkeypatch, events):
    asked = []
    monkeypatch.setattr(demarrage, "show", lambda action=None: asked.append(action) or _Splash(events))
    return asked


# ---- when it shows -------------------------------------------------------------------

@windows_only
def test_it_is_for_the_editor_on_windows_and_never_for_a_menu_of_the_explorer(monkeypatch):
    monkeypatch.delenv("EDITOR_SPLASH")
    monkeypatch.setattr(sys, "argv", ["app"])
    assert demarrage.wanted(None)
    monkeypatch.setattr(sys, "argv", ["app", "C:/a.pdf"])
    assert demarrage.wanted(None)
    assert not demarrage.wanted(("assemble", ["a.pdf", "b.pdf"]))
    assert not demarrage.wanted(("searchable", "a.pdf"))
    monkeypatch.setattr(sys, "argv", ["app", "--assembler", "C:/a.pdf"])  # one file: no action
    assert not demarrage.wanted(None)
    monkeypatch.setattr(sys, "argv", ["app"])
    monkeypatch.setattr(sys, "platform", "darwin")
    assert not demarrage.wanted(None)


def test_the_tests_never_show_it():
    assert not demarrage.wanted(None)


def test_run_hands_its_action_to_the_start_window(played, monkeypatch):
    asked = _watch(monkeypatch, played)
    appwin.run(action=("searchable", "a.pdf"))
    assert asked == [("searchable", "a.pdf")]


def test_a_window_in_place_that_takes_the_file_leaves_no_start_window(played, monkeypatch):
    asked = _watch(monkeypatch, played)
    monkeypatch.setattr(_Instance, "claim", lambda self: False)
    monkeypatch.setattr(appwin, "hand_over_message", lambda *_a: True)
    appwin.run("a.pdf")
    assert asked == [] and played == []


# ---- its milestones and its end --------------------------------------------------------

def test_the_bar_follows_what_run_really_does(played, monkeypatch):
    _watch(monkeypatch, played)
    appwin.run()
    assert played == ["launch", "engine", "preload", "platform", "wait", "window", "start", "close", "stop"]
    parts = [part for part, _ in demarrage.STEPS.values()]
    assert list(demarrage.STEPS) == ["start", "engine", "platform", "window"] and parts == sorted(parts)


def test_it_is_gone_before_the_message_of_an_engine_that_fails(played, monkeypatch):
    _watch(monkeypatch, played)
    monkeypatch.setattr(_Engine, "failure", RuntimeError("no engine"))
    with pytest.raises(RuntimeError, match="no engine"):
        appwin.run()
    assert played.index("close") < played.index("message")


def test_it_is_gone_when_the_child_cannot_even_be_launched(played, monkeypatch):
    _watch(monkeypatch, played)

    def refused(self):
        raise OSError("refused")

    monkeypatch.setattr(_Engine, "launch", refused)
    with pytest.raises(OSError, match="refused"):
        appwin.run()
    assert played == ["close"]


@pytest.mark.parametrize("event", ["loaded", "closing"])
def test_it_is_gone_at_the_first_page_loaded_and_at_a_closing_asked(played, monkeypatch, event):
    import webview

    _watch(monkeypatch, played)
    monkeypatch.setattr(appwin, "keep_window", lambda _window: None)
    seen = []

    def start(**_options):
        window = webview.windows.pop()
        ours = [h for h in getattr(window.events, event)._items if h.__module__ == appwin.__name__]
        before = len(played)
        with contextlib.suppress(Exception):  # no page behind this window: what follows fails
            ours[0]()
        seen.extend(played[before:before + 1])

    monkeypatch.setattr(webview, "start", start)
    appwin.run()
    assert seen == ["close"]


@windows_only
@pytest.mark.parametrize("broken", ["wanted", "_live"])
def test_an_error_of_the_start_window_never_stops_the_editor(played, monkeypatch, broken, caplog):
    def fail(*_a):
        raise OSError("no drawing today")

    monkeypatch.setattr(demarrage, "wanted", lambda _action: True)
    monkeypatch.setattr(demarrage, broken, fail)
    appwin.run()
    assert played == ["launch", "preload", "wait", "start", "stop"]
    assert _until(lambda: "start window could not" in caplog.text)
    assert "no drawing today" in caplog.text


# ---- the native window, never visible ------------------------------------------------

def _until(condition, seconds=10.0):
    limit = time.monotonic() + seconds
    while not condition() and time.monotonic() < limit:
        time.sleep(0.01)
    return condition()


@pytest.fixture
def hidden(monkeypatch):
    """The real window, kept hidden, as ``show`` gives it."""
    monkeypatch.setattr(demarrage, "_SHOW", 0)
    made = []

    def build():
        splash = demarrage.Splash()
        made.append(splash)
        splash.open()
        return splash

    yield build
    for splash in made:
        splash.close()
        assert _until(lambda: splash._window is None)


@windows_only
def test_the_window_takes_no_keyboard_no_button_of_the_task_bar_and_ends_when_closed(hidden, caplog):
    splash = hidden()
    assert _until(lambda: splash._window), caplog.text
    user32 = ctypes.WinDLL("user32")
    window = ctypes.c_void_p(splash._window)
    style = user32.GetWindowLongW(window, -20)
    for flag in (0x80000, 0x80, 0x08000000):  # layered, tool window, no activation
        assert style & flag, hex(style)
    assert not user32.IsWindowVisible(window)  # this test shows nothing to the user of the PC
    splash.step("platform")
    splash.close()
    splash.close()
    assert _until(lambda: splash._window is None)
    assert _until(lambda: not user32.IsWindow(window))
    assert not caplog.records


@windows_only
def test_the_window_ends_by_itself_when_nobody_closes_it(hidden, monkeypatch):
    monkeypatch.setattr(demarrage, "LONGEST", 0.5)
    splash = hidden()
    assert _until(lambda: splash._window)
    assert _until(lambda: splash._window is None, 5)


@windows_only
def test_closed_before_it_could_show_it_never_shows(monkeypatch):
    monkeypatch.setattr(demarrage, "_SHOW", 0)
    splash = demarrage.Splash()
    splash.close()
    splash.open()
    assert _until(lambda: not any(t.name == "start-window" for t in demarrage.threading.enumerate()))
    assert splash._window is None


def test_the_place_read_is_the_one_the_editor_writes(tmp_path, monkeypatch):
    from app.routes import fenetre

    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    assert demarrage._kept_place() is None
    fenetre.write_window({"x": -1900, "y": 40, "largeur": 1280, "hauteur": 860, "etat": "normale"})
    assert demarrage._kept_place() == (-1900, 40, -620, 900)
    for broken in ("{", "[]", '{"fenetre": null}', '{"fenetre": {"x": "a"}}'):
        (tmp_path / "fenetre.json").write_text(broken, encoding="utf-8")
        assert demarrage._kept_place() is None, json.dumps(broken)


# ---- the drawing -----------------------------------------------------------------------

def _pixel(picture, x, y):
    width, _height, raw = picture
    at = 4 * (y * width + x)
    return tuple(raw[at:at + 4])  # blue, green, red, opacity


@windows_only
@pytest.mark.parametrize("scale", [1.0, 1.5, 2.0])
def test_it_is_drawn_at_the_size_of_the_screen_from_larger_images(scale):
    import pymupdf

    picture = width, height, raw = demarrage.image(scale)
    assert (width, height) == (round(760 * scale), round(430 * scale)) and len(raw) == 4 * width * height
    ground, logo = (pymupdf.Pixmap(str(demarrage.IMAGES / name)) for name in ("demarrage.png", "logo.png"))
    assert ground.width >= width and ground.height >= height
    assert logo.width >= 415 * scale
    assert _pixel(picture, 0, 0)[3] == 0  # a round corner
    assert _pixel(picture, width // 2, height // 2)[3] == 255
    blue, _green, red, _ = _pixel(picture, round(420 * scale), round(250 * scale))
    assert red > 180 and blue < 60  # the orange P


@windows_only
def test_the_bar_goes_as_far_as_the_start_and_the_words_change():
    def filled(progress):
        picture = demarrage.image(1.0, progress=progress, status="x")
        return sum(_pixel(picture, x, 428)[2] > 200 for x in range(760))

    assert abs(filled(0.38) - 0.38 * 760) < 15 and abs(filled(0.88) - 0.88 * 760) < 15
    assert demarrage.image(1.0, "1.0") != demarrage.image(1.0, "2.0")
    assert demarrage.image(1.0, status="a") != demarrage.image(1.0, status="b")


def test_it_imports_nothing_that_loads_slowly():
    source = Path(demarrage.__file__).read_text(encoding="utf-8")
    for heavy in ("tkinter", "clr", "webview", "pyi_splash", "app.routes", "app.engine"):
        assert f"import {heavy}" not in source and f"from {heavy}" not in source
