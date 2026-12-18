"""Step 47: a process of the window that holds ``recents.lock`` and does not give it back (frozen,
held by a long computation, suspended) holds the home screen of every other window: the reading
of the list waits ``LOCK_WAIT`` (5 s), then answers 503 ``recents_busy``; the page says nothing and
shows no list. The opening of a file told meanwhile (``POST /api/recents/open``, sent once in the
background by the page) waits as long, is refused the same way and is never told again: the file
opened never enters the list.

``read()`` of app/routes/recents.py takes the lock shared by the processes with ``LOCK_WAIT``
seconds of patience, as a change does.

Expected (recette 47, point 4: nothing waits more than one second at the display of the list,
the home screen is never held; the brief of the pass: a process that holds the lock and dies, or
does not give it back, holds neither the home screen nor the opening of a file): the reading of the
list answers within about one second while another process holds the lock.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

import httpx
import pytest

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

windows_only = pytest.mark.skipif(os.name != "nt", reason="msvcrt.locking, the lock of the window on Windows")

HOLDER = r"""
import msvcrt, os, sys, time
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT | os.O_BINARY)
os.lseek(fd, 0, 0)
msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)   # what _lock_fd of app/routes/recents.py takes
open(sys.argv[2], "w").close()
time.sleep(60)                            # a process that does not give the lock back
"""

DISPLAY_LIMIT = 1.5   # seconds: one second of the recette, plus the time of a local call


class Precondition(Exception):
    """A precondition of the decor that failed: never taken for the failure the xfail expects."""


def _need(condition, detail="") -> None:
    if not condition:
        raise Precondition(detail)


@windows_only
def test_a_lock_not_given_back_never_holds_the_reading_of_the_list(make_server, tmp_path, monkeypatch):
    prefs = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(prefs / "preferences.json"))
    docs = tmp_path / "docs"
    docs.mkdir()
    files = []
    for name in ("alpha.pdf", "beta.pdf"):
        (docs / name).write_bytes(b"%PDF-1.4\n")
        files.append(str(docs / name))
    server = make_server()

    def call(route, body=None):
        started = time.monotonic()
        got = httpx.request("GET" if body is None else "POST", server.url + "/api/recents" + route,
                            json=body, headers=server.headers(), timeout=30)
        return got, time.monotonic() - started

    _need(call("/open", {"path": files[0]})[0].status_code == 200, "the opening was not told")
    first, took = call("")
    # precondition: the list holds the file and answers at once while nobody holds the lock
    _need([e["path"] for e in first.json()["recents"]] == [files[0]] and took < DISPLAY_LIMIT, took)

    script = tmp_path / "holder.py"
    script.write_text(HOLDER, encoding="utf-8")
    flag = tmp_path / "held"
    holder = subprocess.Popen([sys.executable, str(script), str(prefs / "recents.lock"), str(flag)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 60
        while not flag.exists():
            if holder.poll() is not None:   # the detail waits for the end of the holder: asked only then
                raise Precondition(holder.communicate())
            _need(time.monotonic() < deadline, "the holder never took the lock")
            time.sleep(0.05)
        _need(holder.poll() is None, "the holder died")   # the other process holds the lock now
        reading, took = call("")
    finally:
        holder.kill()
        holder.communicate(timeout=30)
    assert took < DISPLAY_LIMIT, (
        f"the reading of the list waited {took:.1f} s while another process held the lock "
        f"(answer {reading.status_code} {reading.text[:80]})")
