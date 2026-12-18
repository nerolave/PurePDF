"""Step 47, B04: a child of the window killed while it writes the list leaves a file
``.recents-*.tmp`` that holds every path, and « Ne plus garder les fichiers récents » does not
delete it.

``_save`` of app/routes/recents.py writes the list to ``.recents-<random>.tmp`` in the folder of
the preferences, then moves it on ``recents.json``. A child of the window killed between the two
(« Fermer de force » kills it, the end of the window ends it by ``os._exit``, a crash) leaves that
temporary file, full of paths. Nothing removes it afterwards: neither the next writings nor
« Ne plus garder les fichiers récents » (``set_kept(False)`` deletes ``recents.json`` only).

Path: two files opened (the list holds their paths); a second process of the window (the child
of a tab, same folder of preferences) is killed while it writes the list; then
``POST /api/recents/keep {"keep": false}``, the call of « Ne plus garder les fichiers récents ».

Expected (recette 47, point 9: the button stops the writing of the list and deletes it; the
question of the page says « La liste, les fichiers épinglés et la dernière session sont
effacés »): once the list is no longer kept, no file of the folder of the preferences holds a
path of the list.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

from app.routes import recents
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROOT = Path(recents.__file__).resolve().parents[2]

CHILD = r"""
import os, sys, time
sys.path.insert(0, sys.argv[1])
from app.routes import recents

def held(tmp, target):
    open(sys.argv[2], "w").close()   # the temporary file is written, the move not done yet
    time.sleep(120)                  # killed here, as « Fermer de force » kills a child

recents.replace_flushed = held
recents.record_open(sys.argv[3])
"""


def test_no_longer_keeping_leaves_no_path_after_a_child_killed_while_writing(make_server, tmp_path, monkeypatch):
    prefs = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(prefs / "preferences.json"))
    docs = tmp_path / "dossier secret"
    docs.mkdir()
    files = []
    for name in ("alpha.pdf", "beta.pdf", "gamma.pdf"):
        (docs / name).write_bytes(b"%PDF-1.4\n")
        files.append(str(docs / name))
    server = make_server()

    def call(route, body=None):
        return httpx.request("GET" if body is None else "POST", server.url + "/api/recents" + route,
                             json=body, headers=server.headers(), timeout=20)

    for path in files[:2]:
        assert call("/open", {"path": path}).status_code == 200
    # precondition: the list holds the two paths
    assert [e["path"] for e in call("").json()["recents"]] == [files[1], files[0]]

    script = tmp_path / "child.py"
    script.write_text(CHILD, encoding="utf-8")
    flag = tmp_path / "writing"
    child = subprocess.Popen([sys.executable, str(script), str(ROOT), str(flag), files[2]],
                             env=dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p)), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 60
        while not flag.exists():
            assert child.poll() is None, child.communicate()
            assert time.monotonic() < deadline, "the child never wrote the list"
            time.sleep(0.05)
    finally:
        child.kill()           # TerminateProcess, as _Engine._kill of app/window.py
        child.communicate(timeout=30)
    # precondition: the child is gone, the list itself is whole (the move was never done)
    assert child.returncode is not None
    assert [e["path"] for e in call("").json()["recents"]] == [files[1], files[0]]

    off = call("/keep", {"keep": False})   # « Ne plus garder les fichiers récents »
    assert off.status_code == 200, off.text  # the lock of the killed child was released
    assert off.json()["kept"] is False and not (prefs / "recents.json").exists()

    left = {}
    for stored in prefs.iterdir():
        data = stored.read_bytes()
        if any(os.path.basename(p).encode() in data for p in files) or b"dossier secret" in data:
            left[stored.name] = len(data)
    assert not left, (f"after « Ne plus garder les fichiers récents », files of the folder of the "
                      f"preferences still hold paths of the list: {left}")


def test_the_next_writing_removes_the_copy_left_and_never_a_file_of_another_prefix(make_server, tmp_path, monkeypatch):
    """A writing made under the lock removes the temporary copies a dead process left; the
    temporary files of the preferences (another prefix) stay, there and at « Ne plus garder »."""
    prefs = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(prefs / "preferences.json"))
    docs = tmp_path / "dossier secret"
    docs.mkdir()
    files = []
    for name in ("alpha.pdf", "beta.pdf", "gamma.pdf"):
        (docs / name).write_bytes(b"%PDF-1.4\n")
        files.append(str(docs / name))
    server = make_server()

    def call(route, body=None):
        return httpx.request("GET" if body is None else "POST", server.url + "/api/recents" + route,
                             json=body, headers=server.headers(), timeout=20)

    assert call("/open", {"path": files[0]}).status_code == 200
    other = prefs / ".preferences-abc123.tmp"   # a copy of the preferences, not of the list
    other.write_text("{}", encoding="utf-8")

    script = tmp_path / "child.py"
    script.write_text(CHILD, encoding="utf-8")
    flag = tmp_path / "writing"
    child = subprocess.Popen([sys.executable, str(script), str(ROOT), str(flag), files[2]],
                             env=dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p)), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 60
        while not flag.exists():
            assert child.poll() is None, child.communicate()
            assert time.monotonic() < deadline, "the child never wrote the list"
            time.sleep(0.05)
    finally:
        child.kill()
        child.communicate(timeout=30)
    left = sorted(p.name for p in prefs.glob(".recents-*.tmp"))
    assert left, "precondition: the killed child left its copy of the list"

    assert call("/open", {"path": files[1]}).status_code == 200   # the next writing
    assert sorted(p.name for p in prefs.glob(".recents-*.tmp")) == [], "the copy left stays after a writing"
    assert other.exists(), "a writing of the list deleted a file of the preferences"
    assert [e["path"] for e in call("").json()["recents"]] == [files[1], files[0]]

    assert call("/keep", {"keep": False}).status_code == 200
    assert other.exists(), "« Ne plus garder » deleted a file of the preferences"
