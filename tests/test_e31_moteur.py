"""Step 31: the server and the engine in a child process of the window (recette 31).

The child is started here as the window starts it, ``python -P -m app --serve 0 --child`` with
its standard input and output in pipes, and the routes of the tests of this step, a package
written in the folder of the test and named by ``EDITOR_TEST_ROUTES`` (point 13; ``ROUTES``
below, imported by the tests of tests/e2e/test_e31_*.py too):

* ``POST /api/e31/hold`` holds the document lock until ``/api/e31/release`` or ``seconds``
  (a long computation, as the listing of a form of 1 776 fields held it 36 s);
* ``POST /api/e31/die`` ends the process at once (a crash of the engine, point 8);
* ``POST /api/e31/slow-write`` replaces the writer of the save by one that writes half of the
  file, creates the file ``signal``, waits ``pause`` seconds, then writes the rest (point 12).

Points proved here: 2 (the job object, by a real window in tests/e2e/test_e31_fenetre.py),
3, 10 (the closing asks the child within 0.5 s), 11 and 12 (the end of the input, a kill
during a save), 13 (no route of the tests when frozen), and what the parent imports (point 4).
"""

from __future__ import annotations

import contextlib
import os
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parents[1]
ADDRESS = re.compile(r"^http://127\.0\.0\.1:(\d+)/#token=([A-Za-z0-9_-]+)$")


class Precondition(Exception):
    """A setup of a test that did not hold (31/B01): it reads apart from a defect of the
    behaviour under test, which raises AssertionError."""

ROUTES = '''
"""Routes of the tests of step 31, never in app/ (tests/test_e31_moteur.py)."""
import os
import threading
import time

from fastapi import APIRouter

from app.engine import document

router = APIRouter(prefix="/api/e31")
_free = threading.Event()


@router.post("/hold")
def hold(body: dict):
    _free.clear()
    with document._lock:
        _free.wait(float(body.get("seconds", 60)))
    return {"held": True}


@router.post("/release")
def release():
    _free.set()
    return {"released": True}


@router.post("/die")
def die():
    os._exit(3)


@router.post("/slow-write")
def slow_write(body: dict):
    pause = float(body.get("pause", 60))
    signal = str(body["signal"])

    def writer(work, tmp, options):
        data = work.tobytes(**options)
        with open(tmp, "wb") as fh:
            fh.write(data[: len(data) // 2])
            fh.flush()
            os.fsync(fh.fileno())
            open(signal, "w").close()
            time.sleep(pause)
            fh.write(data[len(data) // 2:])

    document._write = writer
    return {"slow": True}
'''


def routes_package(folder: Path) -> str:
    """Write the package of the routes of the tests in ``folder``; return its name."""
    name = f"e31_routes_{uuid.uuid4().hex[:8]}"
    package = folder / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "e31.py").write_text(ROUTES, encoding="utf-8")
    return name


def venv_python() -> str:
    """The Python of the first .venv above the project (the one with PyMuPDF), else this one."""
    for folder in [ROOT, *ROOT.parents]:
        candidate = folder / ".venv" / "Scripts" / "python.exe"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def tree(pid: int) -> list:
    import psutil

    try:
        root = psutil.Process(pid)
        return [root, *root.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []


def end_all(members) -> list:
    """Kill these processes; return those still alive after 10 s."""
    import psutil

    for member in members:
        with contextlib.suppress(psutil.NoSuchProcess):
            member.kill()
    _gone, alive = psutil.wait_procs(list(members), timeout=10)
    return alive


class Child:
    """``python -P -m app --serve 0 --child`` as the window starts it, the routes of the tests in."""

    def __init__(self, tmp_path: Path, **env):
        folder = tmp_path / "routes"
        name = routes_package(folder)
        run_dir = tmp_path / "cwd"
        run_dir.mkdir(exist_ok=True)
        environ = dict(os.environ, EDITOR_TEST_ROUTES=name,
                       PYTHONPATH=os.pathsep.join([str(folder), str(ROOT)]))
        environ.update(env)
        self.proc = subprocess.Popen([venv_python(), "-P", "-m", "app", "--serve", "0", "--child"],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=run_dir,
                                     env=environ, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.members = {}
        got = {}
        reader = threading.Thread(target=lambda: got.setdefault("line", self.proc.stdout.readline()),
                                  daemon=True)
        reader.start()
        reader.join(30)
        line = got.get("line", b"").decode("ascii", "replace").strip()
        found = ADDRESS.match(line)
        if not found:
            self.close()
            raise Precondition(f"the child gave no address: {line!r}")
        self.port, self.token = int(found.group(1)), found.group(2)
        self.url = f"http://127.0.0.1:{self.port}"
        self.seen()

    def seen(self) -> list:
        for member in tree(self.proc.pid):
            self.members[member.pid] = member
        return list(self.members.values())

    def client(self, timeout: float = 120):
        import httpx

        return httpx.Client(base_url=self.url, headers={"X-Editor-Token": self.token},
                            timeout=timeout, trust_env=False)

    def kill(self) -> None:
        assert end_all(self.seen()) == []

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self.proc.stdin.close()
        alive = end_all(self.seen())
        assert alive == [], f"processes of the child left: {[m.pid for m in alive]}"


@pytest.fixture
def child(tmp_path):
    started = []

    def factory(**env) -> Child:
        c = Child(tmp_path, **env)
        started.append(c)
        return c

    yield factory
    for c in started:
        c.close()


def _pdf(path: Path, pages: int = 3) -> Path:
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    doc.save(path)
    return path


def _in_background(fn):
    out = {}

    def run():
        try:
            out["value"] = fn()
        except Exception as exc:  # noqa: BLE001 - the call is cut by the end of the child
            out["error"] = exc

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t, out


def _wait_file(path: Path, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while not path.exists():
        if time.monotonic() >= deadline:
            raise Precondition(f"{path.name} never appeared")
        time.sleep(0.1)


# ---- point 3: 127.0.0.1 only, the token, the native API ------------------------------


def _lan_addresses() -> list[str]:
    found = set()
    with contextlib.suppress(OSError):
        found.update(socket.gethostbyname_ex(socket.gethostname())[2])
    return sorted(a for a in found if not a.startswith("127."))


def test_child_listens_on_loopback_only_and_wants_its_token(child):
    c = child()
    import httpx

    with httpx.Client(base_url=c.url, timeout=10, trust_env=False) as bare:
        assert bare.get("/api/document").status_code == 403
        assert bare.get("/api/document", headers={"X-Editor-Token": "wrong"}).status_code == 403
    with c.client() as api:
        assert api.get("/api/document").json() == {"open": False}
    for lan in _lan_addresses():
        with pytest.raises(OSError):
            socket.create_connection((lan, c.port), timeout=2).close()


def test_native_api_is_the_contract_plus_restart_engine(monkeypatch):
    import webview

    import app.window as appwin

    captured = {}

    def fake_start(**_kwargs):
        captured["window"] = webview.windows[-1]
        captured["children"] = [m for m in tree(os.getpid())[1:] if "--child" in " ".join(_cmdline(m))]

    monkeypatch.setattr(appwin, "_preload_window_platform", lambda: None)  # no .NET in a test without the real window (step 32)
    monkeypatch.setattr(appwin.webview, "start", fake_start)
    appwin.run()
    window = captured["window"]
    try:
        # step 34: open_tab and close_tab (a child per tab), real_path (the file a path names);
        # version 1.34: toggle_full_screen (F11)
        assert sorted(window._functions) == ["ask_close", "close_tab", "close_window", "is_full_screen",
                                             "minimize_window", "open_tab", "pick_files",
                                             "pick_save_path", "real_path",
                                             "restart_engine", "toggle_full_screen"]
        assert dir(window._js_api) == []
        assert "#token=" in (window.real_url or window.original_url)
        assert captured["children"], "run() started no child --serve --child"
        # the end of run() ends its child
        import psutil

        _gone, alive = psutil.wait_procs(captured["children"], timeout=15)
        assert alive == []
    finally:
        if window in webview.windows:
            webview.windows.remove(window)


def _cmdline(member) -> list[str]:
    try:
        return member.cmdline()
    except Exception:  # noqa: BLE001 - a process gone meanwhile has no command line
        return []


# ---- point 4: the parent launches its child before the heavy imports -------------------


def test_window_module_imports_no_server_nor_engine(tmp_path):
    code = ("import sys, app.__main__, app.window; "
            "print([m for m in ('uvicorn', 'fastapi', 'pymupdf', 'webview', 'app.server', 'app.engine')"
            " if m in sys.modules])")
    out = subprocess.run([venv_python(), "-P", "-c", code], cwd=tmp_path, capture_output=True,
                         text=True, timeout=60, env=dict(os.environ, PYTHONPATH=str(ROOT)))
    assert out.stdout.strip() == "[]", (out.stdout, out.stderr[-800:])


# ---- point 13: the routes of the tests --------------------------------------------------


def test_routes_of_the_tests_only_when_named_and_never_frozen(monkeypatch):
    import app.window as appwin

    monkeypatch.delenv("EDITOR_TEST_ROUTES", raising=False)
    assert appwin._test_route_packages() == ()
    monkeypatch.setenv("EDITOR_TEST_ROUTES", "some_package")
    assert appwin._test_route_packages() == ("some_package",)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert appwin._test_route_packages() == ()


def test_no_route_of_the_tests_without_the_variable(child):
    c = child(EDITOR_TEST_ROUTES="")
    with c.client() as api:
        assert api.post("/api/e31/die", json={}).status_code == 404
    assert c.proc.poll() is None


# ---- point 10: the closing of the window asks the child within 0.5 s ---------------------


def test_closing_asks_the_child_and_a_silent_child_counts_as_modified(child, tmp_path):
    from app.window import modified_or_busy

    c = child()
    pdf = _pdf(tmp_path / "a.pdf")
    with c.client() as api:
        assert modified_or_busy(c.port, c.token) is False  # nothing open
        assert api.post("/api/document/open-path", json={"path": str(pdf)}).status_code == 200
        assert modified_or_busy(c.port, c.token) is False
        assert api.post("/api/pages/rotate", json={"pages": [0], "delta": 90}).status_code == 200
        assert modified_or_busy(c.port, c.token) is True
        assert api.post("/api/document/undo", json={}).status_code == 200
        assert modified_or_busy(c.port, c.token) is False
        held, _ = _in_background(lambda: api.post("/api/e31/hold", json={"seconds": 60}))
        time.sleep(1)
        start = time.monotonic()
        assert modified_or_busy(c.port, c.token) is True  # busy counts as modified
        assert time.monotonic() - start < 1.5
        assert modified_or_busy(c.port, "not-the-token") is True
        with c.client() as other:
            other.post("/api/e31/release", json={})
        held.join(10)
    c.kill()
    assert modified_or_busy(c.port, c.token) is True  # a dead child counts as modified


# ---- points 11 and 12: the end of the input, a kill during a save ----------------------


def _modified_open(api, pdf: Path) -> None:
    assert api.post("/api/document/open-path", json={"path": str(pdf)}).status_code == 200
    assert api.post("/api/pages/rotate", json={"pages": [0], "delta": 90}).status_code == 200


def test_a_child_killed_during_a_save_leaves_the_original_intact(child, tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    pdf = _pdf(folder / "original.pdf")
    original = pdf.read_bytes()
    signal = tmp_path / "half-written"
    c = child()
    with c.client() as api:
        _modified_open(api, pdf)
        assert api.post("/api/e31/slow-write", json={"pause": 60, "signal": str(signal)}).status_code == 200
        saving, said = _in_background(lambda: api.post("/api/document/save", json={}))
        _wait_file(signal)
        # precondition: the save is writing its temporary file, half of it, next to the original
        partial = [p for p in folder.iterdir() if p.name.startswith(".~")]
        if not (len(partial) == 1 and 0 < partial[0].stat().st_size and pdf.read_bytes() == original):
            raise Precondition(f"no half written temporary file next to the intact original: {partial}")
        c.kill()
        saving.join(15)
    assert "error" in said, f"the save answered although the child was killed: {said}"
    assert pdf.read_bytes() == original
    assert pymupdf.open(pdf).page_count == 3


def test_the_end_of_the_input_lets_a_save_in_progress_end(child, tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    pdf = _pdf(folder / "original.pdf")
    original = pdf.read_bytes()
    signal = tmp_path / "half-written"
    c = child()
    with c.client() as api:
        _modified_open(api, pdf)
        assert api.post("/api/e31/slow-write", json={"pause": 3, "signal": str(signal)}).status_code == 200
        _in_background(lambda: api.post("/api/document/save", json={}))
        _wait_file(signal)
        c.proc.stdin.close()  # what the window does when it is closed
        assert c.proc.wait(timeout=20) == 0
    written = pdf.read_bytes()
    assert written != original
    assert pymupdf.open(pdf)[0].rotation == 90
    assert [p.name for p in folder.iterdir()] == ["original.pdf"]


def test_the_end_of_the_input_ends_a_child_held_by_a_computation(child):
    c = child()
    with c.client() as api:
        _in_background(lambda: api.post("/api/e31/hold", json={"seconds": 120}))
        time.sleep(1)
        start = time.monotonic()
        c.proc.stdin.close()
        assert c.proc.wait(timeout=20) == 0
        took = time.monotonic() - start
    # it gave the document its 10 s (a save would have ended), then ended anyway
    assert 8 < took < 16, took


# ---- point 7 on the side of the window: restart_engine ----------------------------------


def test_restart_replaces_the_child_once(tmp_path, monkeypatch):
    import psutil

    from app.window import _Engine

    monkeypatch.chdir(tmp_path)
    engine = _Engine()
    engine.launch()
    try:
        engine.wait_ready()
        first_port, first_token = engine.current
        first = tree(engine.proc.pid)
        start = time.monotonic()
        address = engine.restart(first_token)
        assert time.monotonic() - start < 5
        port, token = engine.current
        assert (port, token) != (first_port, first_token)
        assert address == f"http://127.0.0.1:{port}/#token={token}&forced=1"
        _gone, alive = psutil.wait_procs(first, timeout=5)
        assert alive == [], "the first child is still alive"
        # a second call of the same page (the token it had) starts no other child
        pid = engine.proc.pid
        assert engine.restart(first_token) == address
        assert engine.proc.pid == pid
        last = tree(engine.proc.pid)
    finally:
        engine.stop()
    _gone, alive = psutil.wait_procs(last, timeout=10)
    assert alive == []
