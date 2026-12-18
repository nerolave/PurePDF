"""Step 31, B03 by category: the child keeps the isolation of the window and imports its copy of app.

tests/test_e31_enfant_sans_isolation_python.py proves the case found (``-E -s`` of the shortcut,
a PYTHONPATH or a PYTHONHOME of the PC). Here the rest of the category:

* every isolation option of the window (``sys.flags``: ``-I``, ``-E``, ``-s``, ``-P``) is on the
  command of the child, and none is added from a variable of the environment; the frozen
  executable has none of them (unit test of ``_Engine._command``);
* a window started with ``-I`` starts a child that ignores a PYTHONPATH of the PC, and the real
  process of the child (behind the launcher ``python.exe`` of the venv) runs with ``-I``;
* the child imports the same copy of ``app`` as the window, though the current folder and the
  PYTHONPATH both hold another ``app`` (the PYTHONPATH prefixed by the window at the first round
  no longer serves under ``-E``: the child puts the folder of the copy first itself).

Not proved here: the user site-packages that ``-s`` keeps away, which the venv of the project
never loads (``include-system-site-packages = false``); the option itself is proved on the
command.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

import app.window as appwin

COPY = Path(__file__).resolve().parents[1]
NOW = dict(isolated=0, ignore_environment=0, no_user_site=0, safe_path=False)


def venv_python() -> str:
    for folder in [COPY, *COPY.parents]:
        candidate = folder / ".venv" / "Scripts" / "python.exe"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _options(command: list[str]) -> list[str]:
    """The options of the interpreter, before ``-c``."""
    return command[1:command.index("-c")]


@pytest.mark.parametrize("flags, expected", [
    ({}, ["-P"]),
    ({"ignore_environment": 1, "no_user_site": 1}, ["-E", "-s", "-P"]),
    ({"safe_path": True}, ["-P"]),
    ({"isolated": 1, "ignore_environment": 1, "no_user_site": 1, "safe_path": True},
     ["-I", "-E", "-s", "-P"]),
    ({"no_user_site": 1}, ["-s", "-P"]),
])
def test_the_command_of_the_child_carries_the_isolation_of_the_window(flags, expected, monkeypatch):
    monkeypatch.setenv("PYTHONNOUSERSITE", "1")  # a variable the window may ignore: never read
    monkeypatch.setenv("PYTHONSAFEPATH", "1")
    command = appwin._Engine._command(SimpleNamespace(**{**NOW, **flags}))
    assert command[0] == sys.executable
    assert _options(command) == expected
    assert command[-3:] == ["--serve", "0", "--child"]
    # the folder of this copy goes first on the path of the child, given by the window
    assert Path(command[command.index("-c") + 2]).resolve() == COPY


def test_the_command_of_the_child_is_the_frozen_executable_alone_when_frozen(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    flags = SimpleNamespace(isolated=1, ignore_environment=1, no_user_site=1, safe_path=True)
    assert appwin._Engine._command(flags) == [sys.executable, "--serve", "0", "--child"]


# the window process, reduced to what starts the child; it asks the child, when the routes of
# the tests are there, which app it imported
PARENT = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
os.chdir(sys.argv[2])
out = sys.argv[3]
import psutil
import app.window as w
report = {"window": w.__file__, "flags": [sys.flags.isolated, sys.flags.ignore_environment], "pids": [], "lines": []}
engine = w._Engine()
engine.launch()
try:
    engine.wait_ready(60)
    members = [psutil.Process(engine.proc.pid), *psutil.Process(engine.proc.pid).children(recursive=True)]
    report["pids"] = [m.pid for m in members]
    report["lines"] = [m.cmdline() for m in members]
    if os.environ.get("EDITOR_TEST_ROUTES"):
        import httpx
        port, token = engine.current
        reply = httpx.get("http://127.0.0.1:%d/api/e31who" % port, headers={"X-Editor-Token": token},
                          timeout=20, trust_env=False)
        report["who"] = reply.json()
    report["ready"] = True
except Exception as exc:
    report["error"] = repr(exc)
finally:
    engine.stop(wait=2)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh)
"""

WHO = '''
import app
import app.window
from fastapi import APIRouter

router = APIRouter(prefix="/api/e31who")


@router.get("")
def who():
    return {"app": app.__file__, "window": app.window.__file__}
'''


def _decoy_app(folder: Path) -> Path:
    """A folder holding another ``app`` package, which cannot be imported."""
    (folder / "app").mkdir(parents=True)
    (folder / "app" / "__init__.py").write_text(
        'raise ImportError("another app, not the one of the window")\n', encoding="utf-8")
    (folder / "app" / "__main__.py").write_text(
        'raise SystemExit("another app, not the one of the window")\n', encoding="utf-8")
    return folder


def _run_window(options: list[str], env: dict, tmp_path: Path, run_dir: Path) -> dict:
    import psutil

    report_file = tmp_path / "report.json"
    subprocess.run([venv_python(), *options, "-c", PARENT, str(COPY), str(run_dir),
                    str(report_file)], env=env, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not report_file.is_file():
        raise RuntimeError("precondition: the window process wrote no report")
    report = json.loads(report_file.read_text(encoding="utf-8"))
    print(f"\n{options}: {report}")
    left = []
    for pid in report["pids"]:
        try:
            left.append(psutil.Process(pid))
        except psutil.NoSuchProcess:
            pass
    for member in left:
        member.kill()
    report["left"] = [m.pid for m in left]
    if Path(report["window"]).resolve().parents[1] != COPY:
        raise RuntimeError(f"precondition: app.window is not the one of the copy: {report['window']}")
    return report


def test_a_window_started_isolated_starts_an_isolated_child(tmp_path):
    shadow = tmp_path / "site-of-the-pc" / "fastapi"
    shadow.mkdir(parents=True)
    (shadow / "__init__.py").write_text(
        'raise ImportError("the fastapi of the PC, not the one of the editor")\n', encoding="utf-8")
    run_dir = _decoy_app(tmp_path / "cwd")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env["PYTHONPATH"] = str(shadow.parent)
    report = _run_window(["-I"], env, tmp_path, run_dir)
    if report["flags"] != [1, 1]:
        raise RuntimeError(f"precondition: the window did not run with -I: {report}")
    assert report.get("ready"), f"the child of a window under -I did not start: {report.get('error')}"
    # the real interpreter of the child (the last of the tree, behind the venv launcher)
    assert "-I" in report["lines"][-1][1:report["lines"][-1].index("-c")], report["lines"]
    assert report["left"] == []


def test_the_child_imports_the_copy_of_the_window_whatever_the_folder_and_the_path(tmp_path):
    routes = tmp_path / "routes"
    name = f"e31who_{uuid.uuid4().hex[:8]}"
    (routes / name).mkdir(parents=True)
    (routes / name / "__init__.py").write_text("", encoding="utf-8")
    (routes / name / "who.py").write_text(WHO, encoding="utf-8")
    decoy = _decoy_app(tmp_path / "decoy")
    run_dir = _decoy_app(tmp_path / "cwd")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    # another app first on the PYTHONPATH of the PC, and in the current folder of the window
    env.update(PYTHONPATH=os.pathsep.join([str(decoy), str(routes)]), EDITOR_TEST_ROUTES=name)
    report = _run_window([], env, tmp_path, run_dir)
    assert report.get("ready"), f"the child did not start: {report.get('error')}"
    assert Path(report["who"]["app"]).resolve().parents[1] == COPY, report["who"]
    assert Path(report["who"]["window"]).resolve() == Path(report["window"]).resolve()
    assert report["left"] == []
