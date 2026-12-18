"""Step 32, points 1 to 4 of the recipe: a faster start, proved without the real window.

1. ``run`` imports the Windows platform of pywebview (pythonnet, .NET, WinForms) by
   ``_preload_window_platform`` after the launch of the child and before its wait, so
   both overlap; the tests that replace ``webview.start`` replace that function too,
   and then ``run`` loads no module of .NET.
2. ``setuptools``, ``pkg_resources`` and ``_distutils_hack`` are in ``EXCLUDED`` of the
   spec, never ``distutils`` (PyInstaller refuses it). The built exe is checked by
   tests/e2e/test_e32_executable_sans_setuptools.py.
3. The child no longer imports numpy at start: not loaded after ``create_app``.
4. ``start_server`` looks at the server every 5 ms.

What reads ``sys.modules`` runs in a new Python process: a test of the real window run
before in the same process would have loaded .NET already.
"""

from __future__ import annotations

import ast
import subprocess
import sys
import textwrap
import time
import types
from pathlib import Path

import pytest

COPY = Path(__file__).resolve().parents[1]
SPEC = COPY / "packaging" / "EditeurPDF.spec"
PLATFORM = ("clr", "clr_loader", "pythonnet", "webview.platforms.winforms", "webview.platforms.edgechromium")


def venv_python() -> str:
    for folder in [COPY, *COPY.parents]:
        candidate = folder / ".venv" / "Scripts" / "python.exe"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _fresh(code: str) -> str:
    """``code`` run by a new Python in the copy; its standard output, or the failure."""
    done = subprocess.run([venv_python(), "-c", textwrap.dedent(code)], cwd=str(COPY),
                          capture_output=True, text=True, timeout=180)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


# ---- point 1 -----------------------------------------------------------------------

class _FakeEngine:
    """The child of the server as ``run`` uses it, writing what is asked in ``events``."""

    events: list = []

    def __init__(self):
        self.current = (None, None)

    def launch(self):
        self.events.append("launch")

    def wait_ready(self):
        self.events.append("wait_ready")

    def address(self):
        return "http://127.0.0.1:9/#token=t"

    def restart(self, _seen=None):
        return None

    def stop(self, *_a, **_k):
        self.events.append("stop")


def test_run_preloads_the_platform_after_the_launch_and_before_the_wait(monkeypatch):
    import webview

    import app.window as appwin

    events = []
    monkeypatch.setattr(_FakeEngine, "events", events)
    monkeypatch.setattr(appwin, "_Engine", _FakeEngine)
    monkeypatch.setattr(appwin, "_preload_window_platform", lambda: events.append("preload"),
                        raising=False)

    def fake_start(**_kwargs):
        events.append("start")
        webview.windows.remove(webview.windows[-1])

    monkeypatch.setattr(appwin.webview, "start", fake_start)
    appwin.run()
    assert events == ["launch", "preload", "wait_ready", "start", "stop"]


def test_run_with_the_preload_replaced_loads_no_dotnet_and_the_real_one_does():
    out = _fresh(f"""
        import sys
        import webview
        import app.window as appwin

        class Engine:
            current = (None, None)
            def launch(self): pass
            def wait_ready(self): pass
            def address(self): return "http://127.0.0.1:9/#token=t"
            def restart(self, seen=None): return None
            def stop(self, *a, **k): pass

        PLATFORM = {PLATFORM!r}
        appwin._Engine = Engine
        real = appwin._preload_window_platform
        appwin._preload_window_platform = lambda: None  # as the tests of run do
        appwin.webview.start = lambda **k: webview.windows.remove(webview.windows[-1])
        appwin.run()
        print("after run:", sorted(m for m in PLATFORM if m in sys.modules))
        real()
        # control: the check sees the platform once the real preload ran
        print("after preload:", "webview.platforms.winforms" in sys.modules and "clr" in sys.modules)
        """)
    assert "after run: []" in out, out
    assert "after preload: True" in out, out


# ---- point 2 -----------------------------------------------------------------------

def _excluded() -> list:
    tree = ast.parse(SPEC.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "EXCLUDED" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("no EXCLUDED in the spec")


def test_spec_excludes_setuptools_but_never_distutils():
    excluded = _excluded()
    assert {"setuptools", "pkg_resources", "_distutils_hack"} <= set(excluded), excluded
    assert "distutils" not in excluded, excluded


# ---- point 3 -----------------------------------------------------------------------

def test_child_server_does_not_import_numpy_at_start():
    out = _fresh("""
        import sys
        from app.server import create_app
        create_app("token", 1)
        print("numpy after create_app:", "numpy" in sys.modules)
        import app.engine.ocr  # loaded by create_app already: numpy comes with its first use only
        import numpy
        print("control:", "numpy" in sys.modules)
        """)
    assert "numpy after create_app: False" in out, out
    assert "control: True" in out, out


# ---- point 4 -----------------------------------------------------------------------

def test_start_server_looks_every_5_ms(monkeypatch):
    import uvicorn
    from fastapi import FastAPI

    import app.window as appwin

    pauses = []
    clock = types.SimpleNamespace(monotonic=time.monotonic,
                                  sleep=lambda s: (pauses.append(s), time.sleep(s)))
    monkeypatch.setattr(appwin, "time", clock)
    real_run = uvicorn.Server.run

    def late_run(self, *a, **k):
        time.sleep(0.05)  # the server starts after a few looks, so the loop pauses
        return real_run(self, *a, **k)

    monkeypatch.setattr(uvicorn.Server, "run", late_run)
    sock = appwin.bind_local_socket()
    server, thread = appwin.start_server(FastAPI(), sock)
    try:
        assert pauses and set(pauses) == {0.005}, pauses
    finally:
        server.should_exit = True
        thread.join(10)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))
