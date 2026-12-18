"""B17, recette point 4: the server listens on 127.0.0.1 only.

Judged on the socket really bound by the launch paths: ``serve()`` (``python -m app
--serve``) binds through ``bind_local_socket``; ``run()`` (the window) serves, since step 31,
from its child process (``serve`` again), whose listening sockets are read from the system.
The bound address must be 127.0.0.1, the page must answer there, and a connection
to a local network address of this machine, if it has one, must be refused.
"""

from __future__ import annotations

import os
import socket
import threading
import time
from urllib.parse import urlsplit

import pytest
import webview

import app.window as appwin


def _lan_addresses() -> list[str]:
    found = set()
    try:
        found.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))  # UDP connect sends nothing; it picks the outbound address
        found.add(probe.getsockname()[0])
    except OSError:
        pass
    finally:
        probe.close()
    return sorted(a for a in found if not a.startswith("127.") and a != "0.0.0.0")


def _accepts(host: str, port: int) -> bool:
    try:
        socket.create_connection((host, port), timeout=2).close()
        return True
    except OSError:
        return False


def _listening_problems(sock: socket.socket) -> list[str]:
    return _address_problems(*sock.getsockname()[:2])


def _address_problems(host: str, port: int) -> list[str]:
    problems = []
    if host != "127.0.0.1":
        problems.append(f"bound to {host}, not 127.0.0.1")
    if not _accepts("127.0.0.1", port):
        problems.append("127.0.0.1 refuses the connection")
    for lan in _lan_addresses():
        if _accepts(lan, port):
            problems.append(f"the local network address {lan} accepts the connection")
    return problems


@pytest.fixture
def bound(monkeypatch):
    """Record every socket the launch paths get from bind_local_socket."""
    sockets = []
    real = appwin.bind_local_socket

    def spy(*args, **kwargs):
        sock = real(*args, **kwargs)
        sockets.append(sock)
        return sock

    monkeypatch.setattr(appwin, "bind_local_socket", spy)
    return sockets


def test_bind_local_socket_listens_on_loopback_only():
    sock = appwin.bind_local_socket()
    try:
        sock.listen()
        assert _listening_problems(sock) == []
    finally:
        sock.close()


def _listening(pids) -> list[tuple[str, int]]:
    """(address, port) of every socket these processes listen on, read from the system."""
    import psutil

    found = []
    for pid in pids:
        try:
            connections = psutil.Process(pid).net_connections(kind="inet")
        except psutil.NoSuchProcess:
            continue
        found += [(c.laddr.ip, c.laddr.port) for c in connections if c.status == psutil.CONN_LISTEN]
    return sorted(found)


def test_run_listens_on_loopback_only(monkeypatch):
    """Since step 31 the server of ``run()`` (the window) is its child process
    (``--serve 0 --child``), which binds in its own process: no spy there. The sockets are read
    from the table of the system instead: every socket the child and its processes listen on
    is 127.0.0.1 on the port of the page, the page answers there, a local network address of
    this machine is refused, and the window itself opens no listening socket."""
    import psutil

    engines = []
    real_launch = appwin._Engine.launch

    def launch(self):
        engines.append(self)
        real_launch(self)

    seen = {}
    before = _listening([os.getpid()])

    def fake_start(**_kwargs):
        win = webview.windows[-1]
        seen["url"] = win.real_url or win.original_url
        root = psutil.Process(engines[0].proc.pid)
        seen["child"] = _listening([root.pid, *(c.pid for c in root.children(recursive=True))])
        seen["window"] = sorted(set(_listening([os.getpid()])) - set(before))
        seen["problems"] = _address_problems("127.0.0.1", urlsplit(seen["url"]).port)
        webview.windows.remove(win)

    monkeypatch.setattr(appwin._Engine, "launch", launch)
    monkeypatch.setattr(appwin, "_preload_window_platform", lambda: None)  # no .NET in a test without the real window (step 32)
    monkeypatch.setattr(appwin.webview, "start", fake_start)
    appwin.run()
    url = urlsplit(seen["url"])
    assert len(engines) == 1
    assert url.hostname == "127.0.0.1"
    assert seen["child"] == [("127.0.0.1", url.port)], seen["child"]
    assert seen["window"] == []
    assert seen["problems"] == []


def test_serve_listens_on_loopback_only(bound, monkeypatch, capsys):
    servers = []
    real_server = appwin.uvicorn.Server

    class Recorded(real_server):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            servers.append(self)

    monkeypatch.setattr(appwin.uvicorn, "Server", Recorded)
    thread = threading.Thread(target=appwin.serve, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not (servers and servers[0].started) and time.monotonic() < deadline and thread.is_alive():
        time.sleep(0.05)
    try:
        assert servers and servers[0].started, "serve() did not start"
        assert len(bound) == 1
        assert _listening_problems(bound[0]) == []
        assert urlsplit(capsys.readouterr().out.strip()).hostname == "127.0.0.1"
    finally:
        if servers:
            servers[0].should_exit = True
        thread.join(10)
