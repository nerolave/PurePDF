"""The browser of the tests falls back on the full Chromium when chrome-headless-shell is blocked.

Recette 10, point 6: the fixture `browser` of tests/conftest.py launches the headless Chromium of
Playwright; when that launch fails (Smart App Control blocking chrome-headless-shell.exe), it
launches the full Chromium of the same revision (channel="chromium") and says it once in the
output. A test that launches Chromium itself goes through the same helper. No browser here: a
fake BrowserType records the launches.
"""

from __future__ import annotations

from pathlib import Path

import pytest

CONFTEST = Path(__file__).resolve().parent / "conftest.py"


@pytest.fixture
def base(request, monkeypatch):
    """The module tests/conftest.py as pytest loaded it, its « said once » flag reset."""
    for plugin in request.config.pluginmanager.get_plugins():
        if Path(getattr(plugin, "__file__", "") or "").resolve() == CONFTEST:
            monkeypatch.setattr(plugin, "_fallback_said", False)
            return plugin
    pytest.fail("tests/conftest.py is not loaded as a plugin")


class FakeBrowserType:
    """A BrowserType whose launch without a channel fails as a blocked chrome-headless-shell does."""

    name = "chromium"

    def __init__(self, headless_works: bool):
        self.headless_works = headless_works
        self.calls = []

    def launch(self, **kwargs):
        self.calls.append(kwargs)
        if not kwargs.get("channel") and not self.headless_works:
            raise RuntimeError("BrowserType.launch: spawn UNKNOWN\nCall log: chrome-headless-shell.exe")
        return ("browser", kwargs.get("channel"))


def test_a_failed_headless_launch_falls_back_on_the_full_chromium_and_says_it_once(base):
    said = []
    fake = FakeBrowserType(headless_works=False)

    first = base.launch_chromium(fake, say=said.append, ignore_default_args=["--hide-scrollbars"])
    second = base.launch_chromium(fake, say=said.append)

    assert first == ("browser", "chromium") and second == ("browser", "chromium")
    assert fake.calls == [
        {"ignore_default_args": ["--hide-scrollbars"]},
        {"ignore_default_args": ["--hide-scrollbars"], "channel": "chromium"},
        {},
        {"channel": "chromium"},
    ], "the fallback keeps the arguments of the test and only adds channel=chromium"
    assert len(said) == 1 and "channel=chromium" in said[0] and "spawn UNKNOWN" in said[0], said
    assert "\n" not in said[0], "the note is one line"


def test_a_headless_launch_that_works_takes_no_fallback(base):
    said = []
    fake = FakeBrowserType(headless_works=True)

    assert base.launch_chromium(fake, say=said.append) == ("browser", None)
    assert fake.calls == [{}] and said == []


def test_a_launch_that_names_its_channel_has_no_fallback(base):
    fake = FakeBrowserType(headless_works=False)

    def refuse(**kwargs):
        fake.calls.append(kwargs)
        raise RuntimeError("chrome not found")

    fake.launch = refuse
    with pytest.raises(RuntimeError):
        base.launch_chromium(fake, say=lambda line: None, channel="chrome")
    assert fake.calls == [{"channel": "chrome"}]


def test_the_browser_fixture_and_the_test_of_scroll_bars_use_the_helper():
    """No other launch of Chromium in the tests bypasses the fallback."""
    tests = Path(__file__).resolve().parent
    offenders = []
    for path in sorted(tests.rglob("*.py")):
        if path.name in {"conftest.py", Path(__file__).name} and path.parent == tests:
            continue
        text = path.read_text(encoding="utf-8")
        if ".chromium.launch(" in text or "browser_type.launch(" in text:
            offenders.append(str(path.relative_to(tests)))
    assert offenders == [], offenders
    conftest = CONFTEST.read_text(encoding="utf-8")
    assert "chromium_launcher(pw.chromium)" in conftest
