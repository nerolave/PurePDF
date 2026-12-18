"""Step 48, variants of B16 (two tabs, two processes, one folder of the preferences): the other
files kept, style_texte.json and the kept signature, and the bounded wait of the lock.

Each tab of the window is its own child process (app/window.py, class _Tabs); a threading.Lock
orders the calls of one child only. The rule of the fix: every read, write and removal of a file
kept holds ``mentions.held``, the lock of the threads and the lock of the file ``<name>.lock``
across processes; past ``LOCK_WAIT`` the call is refused (``preferences_busy``), nothing written.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import httpx
import pymupdf
import pytest

from app.engine.document import DocumentError
from app.routes import mentions, signature_gardee

ROOT = Path(__file__).resolve().parents[1]

try:
    import msvcrt
except ImportError:  # pragma: no cover - not Windows
    msvcrt = None
    import fcntl


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


@pytest.fixture
def second_tab(folder):
    """The child of a second tab: its own process, the same folder of the preferences."""
    env = {**os.environ, "EDITEUR_PDF_PREFERENCES": str(folder / "preferences.json"),
           "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    env.pop("EDITOR_TEST_REAL_WINDOW", None)
    env.pop("EDITEUR_PDF_TEST_EXE", None)
    proc = subprocess.Popen([sys.executable, "-m", "app", "--serve", "0"], cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    killer = threading.Timer(60, proc.kill)
    killer.start()
    try:
        line = proc.stdout.readline().strip()
        killer.cancel()
        assert "/#token=" in line, f"the second server gave no address: {line!r}"
        url, token = line.split("/#token=")
        yield url, {"X-Editor-Token": token}
    finally:
        killer.cancel()
        proc.kill()
        proc.wait(10)


def _png() -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(5, 8, 55, 12), (200, 30, 30, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def _both(tabs, work_a, work_b, rounds):
    """``work_a`` in the first tab and ``work_b`` in the second, ``rounds`` times each, at once;
    every answer that is not 200."""
    refused: list[tuple[int, str]] = []
    start = threading.Barrier(2)

    def tab(n, work):
        url, headers = tabs[n]
        with httpx.Client(timeout=30) as client:
            start.wait()
            for i in range(rounds):
                for r in work(client, url, headers, i):
                    if r.status_code != 200:
                        refused.append((r.status_code, r.text[:120]))

    threads = [threading.Thread(target=tab, args=(0, work_a)), threading.Thread(target=tab, args=(1, work_b))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(180)
    return refused


def test_the_style_written_in_one_tab_and_read_in_the_other_is_never_refused(make_server, folder, second_tab):
    first = make_server()
    tabs = [(first.url, first.headers()), second_tab]

    def write(client, url, headers, i):
        yield client.put(url + "/api/mentions/style", headers=headers,
                         json={"font": "helv", "size": 10 + (i % 20), "color": "#112233"})
        yield client.delete(url + "/api/mentions/style", headers=headers)

    def read(client, url, headers, i):
        for _ in range(3):
            yield client.get(url + "/api/mentions/style", headers=headers)

    refused = _both(tabs, write, read, 60)
    assert refused == [], (len(refused), refused[:3])
    assert not (folder / "style_texte.json").exists()  # the last « Réinitialiser » removed it


def test_a_signature_kept_in_one_tab_and_forgotten_in_the_other_stays_whole(make_server, folder, second_tab):
    first = make_server()
    tabs = [(first.url, first.headers()), second_tab]
    png = _png()

    def keep(client, url, headers, i):
        yield client.post(url + "/api/signature-gardee", headers=headers,
                          json={"kind": "draw", "width": 100 + i, "height": 40, "png": png})
        yield client.get(url + "/api/signature-gardee", headers=headers)

    def forget(client, url, headers, i):
        yield client.delete(url + "/api/signature-gardee", headers=headers)
        yield client.get(url + "/api/signature-gardee", headers=headers)

    refused = _both(tabs, keep, forget, 30)
    assert refused == [], (len(refused), refused[:3])
    # whatever the order, the store is whole: the two files or none (never a description alone)
    kept = {p.name for p in folder.glob("signature_gardee*") if not p.name.endswith(".lock")}
    assert kept in (set(), {"signature_gardee.json", "signature_gardee.png"}), kept
    if kept:
        assert json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))["kind"] == "draw"


def _hold(lock_file: Path) -> int:
    """The lock of ``lock_file`` taken by another handle, as the child of another tab would."""
    fd = os.open(lock_file, os.O_RDWR | os.O_CREAT)
    if msvcrt is not None:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return fd


def _release(fd: int) -> None:
    if msvcrt is not None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
    os.close(fd)


@pytest.mark.parametrize("name, call", [
    ("mentions.json", lambda: mentions.add({"text": "nouvelle"})),
    ("style_texte.json", lambda: mentions.set_style({"font": "helv", "size": 12, "color": "#000000"})),
    ("style_texte.json", lambda: mentions.reset_style()),
    ("signature_gardee.json", lambda: signature_gardee.forget()),
])
def test_a_file_held_by_another_tab_past_the_wait_is_refused_and_nothing_written(folder, monkeypatch, name, call):
    folder.mkdir(parents=True)
    before = {"mentions.json": '{"mentions": [], "place": ""}',
              "style_texte.json": '{"font": "helv", "size": 20, "color": "#ff0000"}',
              "signature_gardee.json": '{"kind": "draw", "format": "png", "width": 10, "height": 10}'}
    for file, text in before.items():
        (folder / file).write_text(text, encoding="utf-8")
    monkeypatch.setattr(mentions, "LOCK_WAIT", 0.3)
    fd = _hold(folder / (name + ".lock"))
    try:
        with pytest.raises(DocumentError) as refused:
            call()
        assert refused.value.code == "preferences_busy"
    finally:
        _release(fd)
    for file, text in before.items():
        assert (folder / file).read_text(encoding="utf-8") == text  # nothing written nor removed
    call()  # the other tab gone, the same call succeeds
