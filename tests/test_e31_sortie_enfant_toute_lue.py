"""Step 31, B02 by category: no standard stream of the child can fill once its address is read.

tests/test_e31_sortie_enfant_jamais_lue.py proves the case found (the messages of PyMuPDF on
``sys.stdout``). Here every other way a writer of the child reaches its standard streams, after
the address, inside the lock of the document as PyMuPDF does: the Python streams
``sys.stdout`` and ``sys.stderr``, the descriptors 1 and 2 of the C runtime of Python, and the
Windows handles ``STD_OUTPUT_HANDLE`` and ``STD_ERROR_HANDLE`` (what a library with its own C
runtime, as MuPDF, writes to). Each writes far more than a pipe holds (256 KiB).

The window process is started as ``python.exe`` (``python -m app``) and as ``pythonw.exe`` (the
shortcut « PurePDF (Python) »), reduced to ``app.window._Engine``, which starts the child
exactly as the window does; the routes that write are a package of the tests named by
``EDITOR_TEST_ROUTES`` (never in app/, never served by the frozen executable). Under pythonw the
window has no standard error of its own: a child left with it would get a pipe nobody reads, or
one whose reader is gone, so the writes there are judged too. The frozen executable is not
started here (tests ``*executable*`` of the arbiter).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

COPY = Path(__file__).resolve().parents[1]
WAYS = ["sys.stdout", "sys.stderr", "fd1", "fd2", "handle_out", "handle_err"]

ROUTES = '''
"""Routes of tests/test_e31_sortie_enfant_toute_lue.py: write to a standard stream, under the lock."""
import ctypes
import os
import sys
from ctypes import wintypes

from fastapi import APIRouter

from app.engine import document

router = APIRouter(prefix="/api/e31out")
LINE = b"MuPDF error: syntax error in content stream " + b"x" * 979 + b"\\n"


def _handle(which):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetStdHandle.restype = wintypes.HANDLE
    k32.WriteFile.argtypes = (wintypes.HANDLE, ctypes.c_char_p, wintypes.DWORD,
                              ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p)
    handle = k32.GetStdHandle(which)

    def write(data):
        done = wintypes.DWORD()
        if not k32.WriteFile(handle, data, len(data), ctypes.byref(done), None):
            raise OSError(ctypes.get_last_error(), "WriteFile")
    return write


def _stream(name):
    def write(data):
        stream = getattr(sys, name)
        stream.write(data.decode("ascii"))
        stream.flush()
    return write


WAYS = {"sys.stdout": _stream("stdout"), "sys.stderr": _stream("stderr"),
        "fd1": lambda data: os.write(1, data), "fd2": lambda data: os.write(2, data),
        "handle_out": _handle(-11), "handle_err": _handle(-12)}


@router.post("/flood")
def flood(body: dict):
    write = WAYS[body["way"]]
    total = int(body.get("bytes", 262144))
    sent = 0
    with document._lock:
        while sent < total:
            write(LINE)
            sent += len(LINE)
    return {"written": sent}
'''

# the window process, reduced to what starts the child (app.window._Engine)
PARENT = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
os.chdir(sys.argv[2])
out = sys.argv[3]
import httpx, psutil
import app.window as w
report = {"window": w.__file__, "results": {}, "pids": [], "streams": [sys.stdout is None, sys.stderr is None]}
engine = w._Engine()
engine.launch()
try:
    engine.wait_ready(60)
    report["pids"] = [engine.proc.pid, *(c.pid for c in psutil.Process(engine.proc.pid).children(recursive=True))]
    port, token = engine.current
    with httpx.Client(base_url="http://127.0.0.1:%d" % port, headers={"X-Editor-Token": token},
                      timeout=20, trust_env=False) as api:
        for way in json.loads(sys.argv[4]):
            try:
                reply = api.post("/api/e31out/flood", json={"way": way})
                report["results"][way] = reply.status_code
            except httpx.TimeoutException:
                report["results"][way] = "no answer within 20 s"
                break
        else:
            report["document"] = api.get("/api/document", timeout=5).status_code
except Exception as exc:
    report["error"] = repr(exc)
finally:
    engine.stop(wait=2)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh)
"""


def venv_scripts() -> Path:
    for folder in [COPY, *COPY.parents]:
        candidate = folder / ".venv" / "Scripts"
        if (candidate / "python.exe").is_file():
            return candidate
    return Path(sys.executable).parent


@pytest.mark.skipif(os.name != "nt", reason="the window of the editor runs on Windows")
@pytest.mark.parametrize("launcher", ["python.exe", "pythonw.exe"])
def test_no_standard_stream_of_the_child_fills_after_its_address(launcher, tmp_path):
    import psutil

    python = venv_scripts() / launcher
    if not python.is_file():
        raise RuntimeError(f"precondition: no {python}")
    routes = tmp_path / "routes"
    name = f"e31out_{uuid.uuid4().hex[:8]}"
    (routes / name).mkdir(parents=True)
    (routes / name / "__init__.py").write_text("", encoding="utf-8")
    (routes / name / "flood.py").write_text(ROUTES, encoding="utf-8")
    run_dir = tmp_path / "cwd"
    run_dir.mkdir()
    report_file = tmp_path / "report.json"
    env = dict(os.environ, EDITOR_TEST_ROUTES=name, PYTHONPATH=str(routes))
    if launcher == "pythonw.exe":
        # as the shortcut started by Explorer: no standard handle at all (the window then has
        # no sys.stdout nor sys.stderr, and a child given its standard error gets none either)
        streams = dict(startupinfo=subprocess.STARTUPINFO(
            dwFlags=subprocess.STARTF_USESTDHANDLES, hStdInput=0, hStdOutput=0, hStdError=0))
    else:
        streams = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    subprocess.run([str(python), "-c", PARENT, str(COPY), str(run_dir), str(report_file),
                    json.dumps(WAYS)], env=env, timeout=300,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **streams)
    if not report_file.is_file():
        raise RuntimeError("precondition: the window process wrote no report")
    report = json.loads(report_file.read_text(encoding="utf-8"))
    print(f"\n{launcher}: {report}")
    left = []
    for pid in report["pids"]:
        try:
            left.append(psutil.Process(pid))
        except psutil.NoSuchProcess:
            pass
    for member in left:
        member.kill()
    if Path(report["window"]).resolve().parents[1] != COPY:
        raise RuntimeError(f"precondition: app.window is not the one of the copy: {report['window']}")
    if launcher == "pythonw.exe" and report["streams"] != [True, True]:
        raise RuntimeError(f"precondition: the window under pythonw has standard streams: {report}")
    if "error" in report:
        raise RuntimeError(f"precondition: the child did not start: {report['error']}")
    assert report["results"] == {way: 200 for way in WAYS}, (
        f"under {launcher}, a write of the child to a standard stream failed or blocked")
    assert report.get("document") == 200
    assert not left, f"processes of the child left: {[m.pid for m in left]}"
