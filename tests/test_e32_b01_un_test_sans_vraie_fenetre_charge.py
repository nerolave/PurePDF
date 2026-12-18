"""Defect B01 of step 32: a test without the real window still loads .NET.

``tests/e2e/test_e01_pont_pywebview_hors_contrat.py`` replaced ``webview.start`` and called
``app.window.run`` without replacing ``app.window._preload_window_platform``: pythonnet
(``clr``) and ``webview.platforms.winforms`` were loaded for real, which point 1 of the
recipe of step 32 forbids.

Expected, for the whole category: every test file of the repository that replaces
``webview.start`` (found by reading the files under ``tests/``) runs, in a new Python
without ``EDITOR_TEST_REAL_WINDOW``, with ``run`` called at least once and no module of
.NET or of the Windows platform of pywebview loaded at the end of its session. Each file
runs in its own pytest process, watched by a small plugin written in ``tmp_path``: a test
of the real window run before in the same process would have loaded .NET already.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
COPY = TESTS.parent
PLATFORM = ("clr", "clr_loader", "pythonnet", "webview.platforms.winforms",
            "webview.platforms.edgechromium")
# ``monkeypatch.setattr(appwin.webview, "start", ...)`` or ``appwin.webview.start = ...``
REPLACES_START = re.compile(r"setattr\(\s*[\w.]*webview\s*,\s*['\"]start['\"]|webview\.start\s*=(?!=)")

PLUGIN = '''
import json, os, sys

calls = []


def pytest_sessionstart(session):
    import app.window as appwin

    real = appwin.run

    def counted(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    appwin.run = counted


def pytest_sessionfinish(session, exitstatus):
    names = %r
    with open(os.environ["E32_B01_REPORT"], "w", encoding="utf-8") as out:
        json.dump({"loaded": [m for m in names if m in sys.modules], "run_calls": len(calls)}, out)
''' % (PLATFORM,)


def venv_python() -> str:
    for folder in [COPY, *COPY.parents]:
        candidate = folder / ".venv" / "Scripts" / "python.exe"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def files_replacing_start() -> list:
    me = Path(__file__).resolve()
    return sorted(p for p in TESTS.rglob("test_*.py")
                  if p.resolve() != me and REPLACES_START.search(p.read_text(encoding="utf-8")))


FILES = files_replacing_start()


def test_the_scan_finds_the_tests_that_replace_webview_start():
    # control of the scan itself: a known file that replaces webview.start is found
    assert TESTS / "test_e01_window_bridge.py" in FILES, FILES


@pytest.mark.parametrize("path", FILES, ids=[p.relative_to(TESTS).as_posix() for p in FILES])
def test_a_test_without_the_real_window_loads_no_dotnet(path, tmp_path):
    (tmp_path / "e32_b01_probe.py").write_text(PLUGIN, encoding="utf-8")
    report = tmp_path / "report.json"
    env = {k: v for k, v in os.environ.items()
           if k not in ("EDITOR_TEST_REAL_WINDOW", "EDITEUR_PDF_TEST_EXE")}
    env["E32_B01_REPORT"] = str(report)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(tmp_path), str(COPY), env.get("PYTHONPATH")]))
    done = subprocess.run(
        [venv_python(), "-m", "pytest", str(path), "-p", "e32_b01_probe", "-p", "no:cacheprovider", "-q"],
        cwd=str(COPY), env=env, capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-4000:]
    seen = json.loads(report.read_text(encoding="utf-8"))
    assert seen["run_calls"] >= 1, f"{path.name} never called app.window.run: {seen}"
    assert seen["loaded"] == [], (
        f"{path.name} replaces webview.start but loaded {seen['loaded']}: "
        "it must replace app.window._preload_window_platform too")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))
