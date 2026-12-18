"""Step 47, B06: a ``recents.json`` momentarily unreadable (its reading refused by another
program, the byte order mark a text editor writes) is read as empty, and the next writing
replaces the whole list, the pinned files included.

``_load`` of app/routes/recents.py turned every OSError and every ValueError into an empty store,
and ``_change`` then wrote that empty store over the file.

A refusal is made two ways. A real one: the test process holds the file and locks its bytes
(``msvcrt.locking``, another handle, as an antivirus or a backup tool holds a file), so Windows
refuses the reading of the server (same process, its own handle), and also the replacement. A
simulated one (substitution, declared): the reading of ``recents.json`` by ``pathlib.Path`` raises
``PermissionError`` while the replacement stays possible, as when the other program lets the file
go between the reading and the writing; only that case lost the list.

Expected (recette 47, points 1 to 3: the list, its pins): a list present but unreadable is never
replaced in silence. A refused reading is tried again briefly, then the gesture fails without
writing anything, with a code and no path. The byte order mark is read. A file truly invalid is
set aside once in the same folder before the list starts again empty, and « Ne plus garder les
fichiers récents » deletes that copy too.
"""

from __future__ import annotations

import json
import os
import httpx
import pytest

from pathlib import Path
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

windows_only = pytest.mark.skipif(os.name != "nt", reason="the lock of bytes of Windows")


def refuse_reading(monkeypatch, store, times=None):
    """The reading of ``store`` refused ``times`` times (always when None); returns the count."""
    count = {"refused": 0}
    for name in ("read_text", "read_bytes"):
        real = getattr(Path, name)

        def refused(self, *args, _real=real, **kwargs):
            if self == store and (times is None or count["refused"] < times):
                count["refused"] += 1
                raise PermissionError(13, "The process cannot access the file", str(self))
            return _real(self, *args, **kwargs)

        monkeypatch.setattr(Path, name, refused)
    return count


@pytest.fixture
def setup(make_server, tmp_path, monkeypatch):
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
                             json=body, headers=server.headers(), timeout=30)

    for path in files[:2]:
        assert call("/open", {"path": path}).status_code == 200
    assert call("/pin", {"path": files[0], "pinned": True}).status_code == 200
    store = prefs / "recents.json"
    before = json.loads(store.read_text(encoding="utf-8"))["recents"]
    assert [(e["path"], e["pinned"]) for e in before] == [(files[1], False), (files[0], True)]  # precondition
    return call, files, store, prefs


class Held:
    """The bytes of the file locked by another handle, as another program holds it."""

    def __init__(self, path):
        import msvcrt

        self.msvcrt = msvcrt
        self.handle = open(path, "rb")
        self.size = max(1, os.path.getsize(path))
        msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, self.size)

    def release(self):
        if self.handle:
            self.handle.seek(0)
            self.msvcrt.locking(self.handle.fileno(), self.msvcrt.LK_UNLCK, self.size)
            self.handle.close()
            self.handle = None


def _entries(store):
    return [(e["path"], e["pinned"]) for e in json.loads(store.read_text(encoding="utf-8-sig"))["recents"]]


GESTURES = (("/open", 2), ("/pin", 1), ("/remove", 1), ("/clear", None), ("/session", 2))


def _body(route, files, n):
    return {"/open": {"path": files[n or 0]}, "/pin": {"path": files[n or 0], "pinned": True},
            "/remove": {"path": files[n or 0]}, "/clear": {}, "/session": {"paths": [files[n or 0]]}}[route]


def _refused(route, got):
    assert got.status_code >= 400, f"{route} answered {got.status_code} while the list was unreadable"
    assert got.json()["error"] == "recents_unreadable", (route, got.json())
    assert "dossier secret" not in got.text and "alpha" not in got.text, f"{route} names a path: {got.text}"


def test_a_reading_refused_makes_every_gesture_fail_without_writing(setup, monkeypatch):
    call, files, store, _prefs = setup
    written = store.read_bytes()
    # a context of its own: undoing the whole monkeypatch would also drop EDITEUR_PDF_PREFERENCES,
    # set by the autouse fixture, and point the next call at the real folder of the user
    with monkeypatch.context() as held:
        refuse_reading(held, store)
        for route, n in GESTURES:
            _refused(route, call(route, _body(route, files, n)))
        reading = call("")
    assert reading.status_code >= 400 and "dossier secret" not in reading.text
    assert store.read_bytes() == written, "the list was written while it could not be read"
    assert _entries(store) == [(files[1], False), (files[0], True)]


@windows_only
def test_a_reading_refused_by_windows_fails_with_its_code(setup):
    call, files, store, _prefs = setup
    written = store.read_bytes()
    held = Held(store)
    try:
        with pytest.raises(PermissionError):
            open(store, "rb").read()   # precondition: the reading is refused by Windows
        answers = {route: call(route, _body(route, files, n)) for route, n in GESTURES}
    finally:
        held.release()
    for route, got in answers.items():
        _refused(route, got)
    assert store.read_bytes() == written, "the list was written while it could not be read"
    assert _entries(store) == [(files[1], False), (files[0], True)]


def test_a_reading_refused_a_moment_is_tried_again(setup, monkeypatch):
    call, files, store, _prefs = setup
    with monkeypatch.context() as held:   # never monkeypatch.undo(): see the test above
        count = refuse_reading(held, store, times=3)
        got = call("/open", {"path": files[2]})
        refused = count["refused"]
    assert got.status_code == 200, got.text
    assert _entries(store) == [(files[2], False), (files[1], False), (files[0], True)], \
        f"the list after a reading refused {refused} times"
    assert refused == 3  # the reading was refused, then allowed


def test_a_byte_order_mark_is_read(setup):
    call, files, store, _prefs = setup
    data = store.read_text(encoding="utf-8")
    store.write_bytes(data.encode("utf-8-sig"))   # as the Notepad of Windows saves it
    assert store.read_bytes()[:3] == b"\xef\xbb\xbf"  # precondition
    listed = call("").json()["recents"]
    assert [(e["path"], e["pinned"]) for e in listed] == [(files[1], False), (files[0], True)]
    assert call("/open", {"path": files[2]}).status_code == 200
    assert _entries(store) == [(files[2], False), (files[1], False), (files[0], True)]


def test_a_file_truly_invalid_is_set_aside_once_then_deleted_by_no_longer_keeping(setup):
    call, files, store, prefs = setup
    broken = store.read_bytes()[:-7]   # cut: no longer JSON
    store.write_bytes(broken)
    assert call("/open", {"path": files[2]}).status_code == 200
    assert _entries(store) == [(files[2], False)]
    aside = [p for p in prefs.iterdir() if p.name.startswith("recents") and p.name not in
             ("recents.json", "recents.lock")]
    assert len(aside) == 1 and aside[0].read_bytes() == broken, [p.name for p in prefs.iterdir()]
    assert call("/open", {"path": files[1]}).status_code == 200   # a valid list now: nothing more aside
    assert [p for p in prefs.iterdir() if p.name.startswith("recents") and p.name not in
            ("recents.json", "recents.lock")] == aside

    assert call("/keep", {"keep": False}).status_code == 200
    left = [p.name for p in prefs.iterdir() if b"dossier secret" in p.read_bytes()]
    assert left == [], f"« Ne plus garder » leaves files that hold paths: {left}"
