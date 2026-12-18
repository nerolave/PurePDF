"""Step 55, point 1 (B11 of step 47), the home screen: while another process of the window holds
``recents.lock`` and does not give it back, the home screen no longer stays empty without a word:
it says that the list is momentarily unavailable, and reads it again by itself once the lock is
given back, without any gesture.

The other process is a child Python of the test that takes the lock as ``_lock_fd`` of
app/routes/recents.py does. The server side is held by tests/test_e55_recents.py.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

import httpx
import pytest
from playwright.sync_api import expect
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"
SAID = "La liste des fichiers récents est momentanément indisponible"

HOLDER = r"""
import msvcrt, os, sys, time
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT | os.O_BINARY)
os.lseek(fd, 0, 0)
msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)   # what _lock_fd of app/routes/recents.py takes
open(sys.argv[2], "w").close()
time.sleep(120)                           # a process that does not give the lock back
"""


def _stop(holder: subprocess.Popen) -> None:
    if holder.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(holder.pid)], capture_output=True, check=False)
    holder.communicate(timeout=30)


@pytest.mark.skipif(os.name != "nt", reason="msvcrt.locking, the lock of the window on Windows")
def test_a_list_held_by_another_process_is_said_unavailable_then_read_again(make_page, server, tmp_path,
                                                                           _preferences_file):
    folder = tmp_path / "dossier client"
    folder.mkdir()
    (folder / "alpha.pdf").write_bytes(b"%PDF-1.4\n")   # only its presence is asked
    got = httpx.post(server.url + "/api/recents/open", json={"path": str(folder / "alpha.pdf")},
                     headers=server.headers(), timeout=20)
    assert got.status_code == 200
    lock = _preferences_file.parent / "recents.lock"
    assert lock.exists()   # precondition: the list was written under its lock

    script = tmp_path / "holder.py"
    script.write_text(HOLDER, encoding="utf-8")
    flag = tmp_path / "held"
    holder = subprocess.Popen([sys.executable, str(script), str(lock), str(flag)],
                              env=dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p)),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 60
        while not flag.exists():
            assert holder.poll() is None, holder.communicate()
            assert time.monotonic() < deadline, "the holder never took the lock"
            time.sleep(0.05)
        page = make_page(server)
        said = page.locator("#rc-home").get_by_text(SAID)
        expect(said).to_be_visible(timeout=5000)
        assert "dossier client" not in said.inner_text() and "alpha" not in said.inner_text()
        expect(page.locator(ROWS)).to_have_count(0)
    finally:
        _stop(holder)   # the other process gives the lock back

    # no gesture: the home screen asks again by itself
    expect(page.locator(ROWS)).to_have_count(1, timeout=10000)
    expect(said).to_have_count(0)
