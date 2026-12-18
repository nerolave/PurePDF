"""Step 25, B11 (01/B29): ``serve(port)`` prints the address and the token before the socket
listens.

Defect: ``python -m app --serve <port>`` printed its line right after binding, then built the
application and started uvicorn: in between, a connection to 127.0.0.1:<port> was refused,
or reached another process listening on 0.0.0.0:<port> (5 connections out of 5).

Expected: the line is printed only once the socket listens and the server answers, so a
connection made as soon as the line is read reaches the server of the editor.

How it is read: ``serve`` runs in a thread of this process; its ``print`` is replaced by a
probe that reads, at the very moment of the print, whether the socket ``serve`` bound is
listening (``SO_ACCEPTCONN``), then asks the server with the token of the line. No process
listens on 0.0.0.0 here (binding the wildcard address would ask the firewall of Windows),
and a connection to a socket bound but not listening is retried by Windows for about two
seconds, long enough for the server to start: the probe reads the state itself instead.
"""

from __future__ import annotations

import re
import socket
import threading
import time

import httpx

from app import window

SO_ACCEPTCONN = getattr(socket, "SO_ACCEPTCONN", 0x0002)
LINE = re.compile(r"^http://127\.0\.0\.1:(\d+)/#token=(\S+)$")


def test_the_line_is_printed_once_the_server_listens_and_answers(monkeypatch):
    socks, servers, seen = [], [], {}
    real_bind = window.bind_local_socket

    def bind(port=0):
        socks.append(real_bind(port))
        return socks[-1]

    real_server = window.uvicorn.Server

    class Server(real_server):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            servers.append(self)

    def probe(*args, **kwargs):
        line = str(args[0]) if args else ""
        found = LINE.match(line)
        if not found:
            seen["error"] = f"unexpected line: {line!r}"
            return
        seen["listening"] = socks[-1].getsockopt(socket.SOL_SOCKET, SO_ACCEPTCONN)
        if seen["listening"]:
            reply = httpx.get(f"http://127.0.0.1:{found.group(1)}/api/document",
                              headers={"X-Editor-Token": found.group(2)}, timeout=10)
            seen["status"] = reply.status_code
        seen["line"] = line

    monkeypatch.setattr(window, "bind_local_socket", bind)
    monkeypatch.setattr(window.uvicorn, "Server", Server)
    monkeypatch.setattr(window, "print", probe, raising=False)
    thread = threading.Thread(target=window.serve, args=(0,), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 60
        while "line" not in seen and "error" not in seen:
            if time.monotonic() > deadline or not thread.is_alive():
                raise RuntimeError(f"serve printed nothing: {seen}")
            time.sleep(0.05)
        if "error" in seen:
            raise RuntimeError(seen["error"])
        assert seen["listening"], "the line was printed before the socket listened"
        assert seen.get("status") == 200, seen
    finally:
        deadline = time.monotonic() + 30
        while not servers and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        for server in servers:
            server.should_exit = True
        thread.join(timeout=30)
        for sock in socks:
            sock.close()
