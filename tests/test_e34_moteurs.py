"""Step 34: one child of the engine per tab (recette 34, points 2, 7 and 8, side of the window).

``app.window._Tabs`` holds the children of the window: the first one (the page shown), one more
per tab opened (``open``, the native ``open_tab``), a spare one started in advance. Proved here
without the real window:

* each child listens on 127.0.0.1 with its own token, and refuses the token of another (point 7);
* closing a tab ends its child, the end of the window ends every child and the spare (point 7);
* killing the window process ends every child, by their job objects (point 7, the list of the
  processes of Windows);
* a restart (« Fermer de force ») replaces only the child named by its token, and the document
  of another tab keeps its changes (point 8);
* a tab opened on the spare child is ready at once (point 10);
* a later launch gives its PDF to the window in place by a named pipe, read as bytes, and ends
  (point 2, a PDF opened from the Explorer).
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import httpx
import pymupdf
import pytest

import app.window as appwin

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(os.name != "nt", reason="the window of the editor is a Windows one")


@pytest.fixture(autouse=True)
def _children_see_the_packages(monkeypatch):
    """Under the Python of the machine (the negative control of `etat.py clore`), conftest.py put the
    site-packages of the .venv in sys.path of this process only: the engine children of these tests
    get the same path. Under the Python of the .venv (the proof), nothing changes."""
    if sys.prefix == sys.base_prefix:
        monkeypatch.setenv("PYTHONPATH", os.pathsep.join(p for p in sys.path if p))


def _tree(pid: int) -> list:
    import psutil

    try:
        root = psutil.Process(pid)
        return [root, *root.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []


def _client(current, timeout: float = 60) -> httpx.Client:
    port, token = current
    return httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-Editor-Token": token},
                        timeout=timeout, trust_env=False)


def _pdf(path: Path, pages: int = 3) -> Path:
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    doc.save(path)
    return path


@pytest.fixture
def tabs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first = appwin._Engine()
    first.launch()
    pool = appwin._Tabs(first)
    try:
        first.wait_ready()
        pool.learn(first)
        yield pool
    finally:
        pool.stop()


def test_each_tab_has_its_own_child_and_token(tabs, tmp_path):
    import psutil

    second = tabs.open()
    third = tabs.open()
    assert second != third
    currents = tabs.current()
    assert len(currents) == 3
    assert len({port for port, _ in currents}) == 3
    assert len({token for _, token in currents}) == 3
    pids = {e.proc.pid for e in tabs.engines}
    assert len(pids) == 3
    # a tab cannot reach the document of another: the token of one is refused by the others
    (port_a, token_a), (port_b, token_b), _ = currents
    with _client((port_a, token_a)) as a:
        a.post("/api/document/open-path", json={"path": str(_pdf(tmp_path / "a.pdf"))}).raise_for_status()
    with httpx.Client(base_url=f"http://127.0.0.1:{port_b}", trust_env=False, timeout=30) as b:
        assert b.get("/api/document", headers={"X-Editor-Token": token_a}).status_code == 403
        assert b.get("/api/document", headers={"X-Editor-Token": token_b}).json() == {"open": False}
    for member in psutil.net_connections("tcp"):
        if member.status == psutil.CONN_LISTEN and member.pid in pids:
            assert member.laddr.ip == "127.0.0.1"


def test_closing_a_tab_ends_its_child_only(tabs):
    import psutil

    tabs.open()
    engine = tabs.engines[1]
    family = _tree(engine.proc.pid)
    first = tabs.engines[0]
    assert tabs.close(engine.current[1]) is True
    _gone, alive = psutil.wait_procs(family, timeout=15)
    assert alive == []
    assert tabs.engines == [first] and first.alive()
    # a token no longer in place (or never given) closes nothing
    assert tabs.close(engine.current[1] or "gone") is False
    assert tabs.close("nobody") is False


def test_the_end_of_the_window_ends_every_child_and_the_spare(tmp_path, monkeypatch):
    import psutil

    monkeypatch.chdir(tmp_path)
    first = appwin._Engine()
    first.launch()
    pool = appwin._Tabs(first)
    stopped = False
    try:
        first.wait_ready()
        pool.open()
        pool.open()
        pool.prepare()  # the spare of the next tab
        members = [m for e in pool.engines + [pool._spare] for m in _tree(e.proc.pid)]
        assert len({e.proc.pid for e in pool.engines + [pool._spare]}) == 4
        start = time.monotonic()
        pool.stop()
        stopped = True
        assert time.monotonic() - start < appwin.END_WAIT + 5
    finally:
        if not stopped:
            pool.stop()  # no child left whatever failed above
    _gone, alive = psutil.wait_procs(members, timeout=15)
    assert alive == []
    with pytest.raises(RuntimeError):
        pool.open()  # nothing starts once the window ends


def test_a_restart_replaces_only_its_child_and_the_others_keep_their_changes(tabs, tmp_path):
    import psutil

    tabs.open()
    first, second = tabs.engines
    with _client(second.current) as b:
        b.post("/api/document/open-path", json={"path": str(_pdf(tmp_path / "b.pdf"))}).raise_for_status()
        b.post("/api/pages/rotate", json={"pages": [0], "delta": 90}).raise_for_status()
    second_pid = second.proc.pid
    old = first.current
    family = _tree(first.proc.pid)
    address = tabs.restart(old[1])
    assert address.endswith("&forced=1")
    assert first.current != old and first.alive()
    _gone, alive = psutil.wait_procs(family, timeout=10)
    assert alive == []
    # the other tab: the same child, its document still open with its change
    assert second.proc.pid == second_pid and second.alive()
    with _client(second.current) as b:
        info = b.get("/api/document").json()
    assert info["open"] and info["modified"] and info["name"] == "b.pdf"
    # the page that saw the old token asks again: the current address, no other child
    pid = first.proc.pid
    assert tabs.restart(old[1]) == address
    assert first.proc.pid == pid
    with pytest.raises(RuntimeError):
        tabs.restart("unknown-token")


def test_any_modified_asks_every_child(tabs, tmp_path):
    tabs.open()
    assert tabs.any_modified() is False
    with _client(tabs.engines[1].current) as b:
        b.post("/api/document/open-path", json={"path": str(_pdf(tmp_path / "m.pdf"))}).raise_for_status()
        assert tabs.any_modified() is False
        b.post("/api/pages/rotate", json={"pages": [0], "delta": 90}).raise_for_status()
    assert tabs.any_modified() is True


def test_a_tab_opened_on_the_spare_child_is_ready_at_once(tabs, monkeypatch):
    tabs.prepare()
    spare = tabs._spare
    spare.wait_ready()
    launched = []
    real = appwin._Engine.launch
    monkeypatch.setattr(appwin._Engine, "launch", lambda self: (launched.append(self), real(self)))
    address = tabs.open()
    # the tab got the spare child, already started: no child launched for it (the time of a new
    # tab is measured in the real window, tests/e2e/test_e34_onglets.py)
    assert tabs.engines[-1] is spare and spare.alive()
    assert address == spare.address()
    assert spare not in launched
    # the next spare is started for the tab after
    deadline = time.monotonic() + 5
    while tabs._spare is None and time.monotonic() < deadline:
        time.sleep(0.05)
    assert tabs._spare is not None


KILLED = textwrap.dedent("""
    import sys, time
    sys.path.insert(0, sys.argv[1])
    import app.window as w
    first = w._Engine(); first.launch(); first.wait_ready()
    pool = w._Tabs(first)
    pool.open(); pool.open()
    print(" ".join(str(e.proc.pid) for e in pool.engines), flush=True)
    time.sleep(120)
""")


def test_killing_the_window_ends_every_child(tmp_path):
    """Point 7: the window killed (as by the task manager), its children end with it."""
    import psutil

    script = tmp_path / "window.py"
    script.write_text(KILLED, encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-P", str(script), str(ROOT)], cwd=tmp_path,
                            stdout=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        line = proc.stdout.readline().decode("ascii").split()
        assert len(line) == 3, line
        children = [psutil.Process(int(pid)) for pid in line]
        members = [m for c in children for m in _tree(c.pid)]
        assert all(m.is_running() for m in members)
        proc.kill()  # TerminateProcess: nothing of the window runs any more
        _gone, alive = psutil.wait_procs(members, timeout=15)
        assert alive == [], f"children left after the window was killed: {[m.pid for m in alive]}"
    finally:
        if proc.poll() is None:
            proc.kill()


# ---- point 2: a PDF opened from the Explorer goes to the window in place ------------------


@pytest.fixture
def address(monkeypatch, tmp_path):
    monkeypatch.setenv("EDITOR_CDP_USER_DATA", str(tmp_path / "wv2"))
    return appwin.instance_address()


def test_the_pipe_takes_a_path_and_only_one_window_holds_it(address, tmp_path):
    got = []
    first = appwin._Instance(address)
    if not first.claim():
        raise RuntimeError("precondition: the pipe of this test is free")
    try:
        assert not appwin._Instance(address).claim(), "a second window took the same pipe"
        pdf = str(tmp_path / "x.pdf")
        # before the page can open it, the path waits
        assert appwin.hand_over(address, pdf)
        assert first.waiting == [os.path.abspath(pdf)]
        first.deliver_to(got.append)
        assert got == [os.path.abspath(pdf)]
        assert appwin.hand_over(address, None)  # a launch without a file: the window comes forward
        assert got[-1] is None
    finally:
        first.close()
    # once closed, the name is free and a launch finds no window
    assert not appwin.hand_over(address, "y.pdf", wait=1)
    again = appwin._Instance(address)
    assert again.claim()
    again.close()


def test_the_pipe_reads_bytes_never_pickle(address, tmp_path):
    import pickle
    from multiprocessing.connection import Client

    marker = tmp_path / "unpickled"

    class Evil:
        def __reduce__(self):
            return (open, (str(marker), "w"))

    got = []
    holder = appwin._Instance(address)
    if not holder.claim():
        raise RuntimeError("precondition: the pipe of this test is free")
    holder.deliver_to(got.append)
    try:
        for payload in (pickle.dumps(Evil()), b"not json", b'{"open": 12}', b'["a.pdf"]',
                        b"x" * (appwin._HAND_OVER_MAX + 10)):
            conn = Client(address, family="AF_PIPE")
            with contextlib.suppress(OSError):
                conn.send_bytes(payload)
            with contextlib.suppress(OSError, EOFError):
                conn.poll(1)
            conn.close()
        time.sleep(0.5)
        assert not marker.exists()
        assert got == []
        # the pipe still serves a real launch after them
        assert appwin.hand_over(address, str(tmp_path / "ok.pdf"))
        assert got == [str(tmp_path / "ok.pdf")]
    finally:
        holder.close()


def test_a_later_launch_hands_its_pdf_over_and_starts_no_child(address, tmp_path, monkeypatch):
    got = []
    holder = appwin._Instance(address)
    if not holder.claim():
        raise RuntimeError("precondition: the pipe of this test is free")
    holder.deliver_to(got.append)
    launched = []
    monkeypatch.setattr(appwin._Engine, "launch", lambda self: launched.append(self))
    monkeypatch.setattr(appwin.webview, "start", lambda **_k: launched.append("window"))
    try:
        appwin.run(str(tmp_path / "second.pdf"))
    finally:
        holder.close()
    assert launched == []
    assert got == [str(tmp_path / "second.pdf")]


def test_windows_of_other_copies_and_tests_have_other_pipes(monkeypatch, tmp_path):
    monkeypatch.setenv("EDITOR_CDP_USER_DATA", str(tmp_path / "a"))
    a = appwin.instance_address()
    monkeypatch.setenv("EDITOR_CDP_USER_DATA", str(tmp_path / "b"))
    b = appwin.instance_address()
    assert a != b
    assert a.startswith("\\\\.\\pipe\\EditeurPDF-")
    monkeypatch.setattr(appwin.sys, "executable", str(tmp_path / "other" / "python.exe"))
    assert appwin.instance_address() != b


def test_real_path_names_one_file_by_any_of_its_paths(tmp_path):
    """B21: a junction (or the case of the letters) names the same file; anything else is None."""
    real = tmp_path / "reel"
    real.mkdir()
    pdf = _pdf(real / "Alpha.pdf")
    link = tmp_path / "lien"
    made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(real)], capture_output=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if made.returncode != 0 or not link.exists():
        raise RuntimeError(f"precondition: no junction made ({made.stderr!r})")
    assert appwin.real_path(str(link / "Alpha.pdf")) == appwin.real_path(str(pdf))
    assert appwin.real_path(str(pdf).upper()) == appwin.real_path(str(pdf))
    # B22: a hard link is the same file; a file not yet written has a name of its own
    hard = tmp_path / "autre nom.pdf"
    os.link(pdf, hard)
    assert appwin.real_path(str(hard)) == appwin.real_path(str(pdf))
    assert appwin.real_path(str(tmp_path / "nouveau.pdf")) != appwin.real_path(str(pdf))
    for bad in (None, "", 12, {}, "a\0b", "x" * 40000):
        assert appwin.real_path(bad) is None
