"""Step 25, B06 (01/B14): WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS inherited from the
environment is not cleared.

Observed: WebView2 reads that variable itself, so a process started with it opens a
debugging port even frozen and without EDITOR_CDP_PORT; the code of the application never
sets it outside that case (probe P9 of step 01).

Refusal proposed (point 6 of recipe 25): only someone who already sets the environment of
the process (so controls the session: he can as well start any program) reaches it, and that
inherited variable is the very channel the tests of the frozen executable and of the launcher
of step 06 use to drive the real window (``tests/fixtures/e06_exe_aides.py``, ``start``):
clearing it would leave those tests blind. This file is the proof that the application itself
opens no port: ``_cdp_settings`` sets the variable only with EDITOR_CDP_PORT, outside the
frozen application, and never with any other value.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from app import window

ROOT = Path(__file__).resolve().parents[1]
VAR = "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"


@pytest.fixture
def env(monkeypatch):
    for key in ("EDITOR_CDP_PORT", "EDITOR_CDP_USER_DATA", VAR, "WEBVIEW2_USER_DATA_FOLDER"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setitem(window.webview.settings, "REMOTE_DEBUGGING_PORT",
                        window.webview.settings.get("REMOTE_DEBUGGING_PORT"))
    return monkeypatch


def test_the_application_sets_no_port_without_editor_cdp_port(env):
    assert window._cdp_settings() is None
    assert VAR not in os.environ


@pytest.mark.parametrize("port", ["9444", "abc", ""])
def test_the_frozen_application_sets_no_port(env, port):
    env.setenv("EDITOR_CDP_PORT", port)
    env.setattr(sys, "frozen", True, raising=False)
    assert window._cdp_settings() is None
    assert VAR not in os.environ


def test_a_bad_port_sets_nothing(env):
    env.setenv("EDITOR_CDP_PORT", "9444 --other-switch")
    assert window._cdp_settings() is None
    assert VAR not in os.environ


def test_only_the_port_asked(env):
    env.setenv("EDITOR_CDP_PORT", "9444")
    window._cdp_settings()
    assert os.environ[VAR] == "--remote-debugging-port=9444"


def test_the_tests_of_the_frozen_executable_drive_it_by_that_variable():
    helpers = (ROOT / "tests" / "fixtures" / "e06_exe_aides.py").read_text(encoding="utf-8")
    assert f'"{VAR}": f"--remote-debugging-port={{cdp_port}}"' in helpers
