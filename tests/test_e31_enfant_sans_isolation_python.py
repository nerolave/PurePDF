"""Step 31, defect: the child of the window drops the ``-E -s`` of the shortcut of the client install.

The shortcut « PurePDF (Python) » of the client install (packaging/client/installer.cmd,
docs/installation.md) starts ``python\\pythonw.exe -E -s -m app``: ``-E`` and ``-s`` keep the
Python settings of the PC (``PYTHONHOME``, ``PYTHONPATH``, the user site-packages) away from the
editor. Since step 31 that process is only the window; the server and the whole engine run in
the child that ``_Engine`` (app/window.py) starts as ``sys.executable -P -m app --serve 0
--child``, without ``-E`` nor ``-s``, and with the whole environment of the PC. A ``PYTHONHOME``
or a ``PYTHONPATH`` left on the PC by another software (an older ``fastapi`` in it, here one
that cannot be imported) now reaches the engine: the child does not start, and the editor that
started before the step no longer opens (under pythonw nothing is even shown).

Expected (recette 31, point 1: the shortcut « PurePDF (Python) » opens the window as before,
the child launched with the same executable): a window process started with ``-E -s`` starts a
child that ignores those settings as the window does, and the child gives its address.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

COPY = Path(__file__).resolve().parents[1]

# the window process of the shortcut, reduced to what starts the child (app.window._Engine)
PARENT = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
os.chdir(sys.argv[2])
import psutil
import app.window as w
print("WINDOW", w.__file__, sys.flags.ignore_environment, sys.flags.no_user_site, flush=True)
engine = w._Engine()
engine.launch()
print("PIDS", *[engine.proc.pid, *(c.pid for c in psutil.Process(engine.proc.pid).children(recursive=True))], flush=True)
try:
    engine.wait_ready(60)
    print("READY", engine.current[0], flush=True)
except RuntimeError as exc:
    print("FAILED", exc, flush=True)
finally:
    engine.stop(wait=2)
"""


def venv_python() -> str:
    for folder in [COPY, *COPY.parents]:
        candidate = folder / ".venv" / "Scripts" / "python.exe"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _settings(kind: str, tmp_path: Path) -> dict:
    if kind == "PYTHONHOME":
        home = tmp_path / "python-of-another-software"
        home.mkdir()
        return {"PYTHONHOME": str(home)}
    shadow = tmp_path / "site-of-the-pc" / "fastapi"
    shadow.mkdir(parents=True)
    (shadow / "__init__.py").write_text(
        'raise ImportError("the fastapi of the PC, not the one of the editor")\n', encoding="utf-8")
    return {"PYTHONPATH": str(shadow.parent)}


@pytest.mark.parametrize("kind", ["PYTHONPATH", "PYTHONHOME"])
def test_the_child_ignores_the_python_settings_of_the_pc_as_the_window_does(kind, tmp_path):
    import psutil

    python = venv_python()
    run_dir = tmp_path / "cwd"
    run_dir.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env.update(_settings(kind, tmp_path))
    # precondition, read apart: with -E -s, these settings do not reach a process of the editor
    alone = subprocess.run([python, "-E", "-s", "-c", "import fastapi, pymupdf, uvicorn"],
                           env=env, cwd=run_dir, capture_output=True, text=True, timeout=120)
    if alone.returncode != 0:
        raise RuntimeError(f"precondition: -E -s does not keep {kind} away: {alone.stderr[-400:]}")

    out = subprocess.run([python, "-E", "-s", "-c", PARENT, str(COPY), str(run_dir)], env=env,
                         capture_output=True, text=True, timeout=180,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    lines = out.stdout.splitlines()
    print("\n" + "\n".join(lines))
    pids = [int(p) for line in lines if line.startswith("PIDS") for p in line.split()[1:]]
    left = []
    for pid in pids:
        try:
            left.append(psutil.Process(pid))
        except psutil.NoSuchProcess:
            pass
    for member in left:
        member.kill()
    window = [line for line in lines if line.startswith("WINDOW")]
    # the app.window of the copy under test (its folder, not its name: true on main as well)
    if not window or not window[0].endswith(" 1 1") or Path(
            window[0][len("WINDOW "):-len(" 1 1")]).resolve().parents[1] != COPY:
        raise RuntimeError(f"precondition: the window process did not run as the shortcut: {out.stderr[-800:]}")
    assert any(line.startswith("READY") for line in lines), (
        f"with {kind} set on the PC, the window started with -E -s gets no engine: "
        f"{[line for line in lines if line.startswith('FAILED')]}")
    assert not left, f"processes of the child left: {[m.pid for m in left]}"
