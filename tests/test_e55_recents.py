"""Step 55, lot A: the deferred defects of the store of the recent files (app/routes/recents.py).

* point 1 (B11 of step 47), the server side: while another holder keeps ``recents.lock``, the
  reading of the list (``GET``) and the start of a launch (``POST /start``) give up within about
  one second with 503 ``recents_busy`` (the page says the list is momentarily unavailable and
  asks again), whatever the patience of a change (``LOCK_WAIT``);
* point 2 (B07): the session told by the page keeps no path with a control character, nor a path
  that is not a PDF;
* point 3 (B12): a list saved in UTF-16 with its byte order mark is read, not set aside;
* point 4 (B13): a second list that is no list at all never replaces the copy set aside of the
  first one;
* point 5 (B14): a path with half a character (a lone surrogate) in ``recents.json`` never makes a
  route answer 500: its entry is dropped, the others stay.

EDITEUR_PDF_PREFERENCES points every test at a folder of its own, never %APPDATA%.
"""

from __future__ import annotations

import json
import os
import time

import httpx
import pytest

from app.routes import recents
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


@pytest.fixture
def prefs(tmp_path, monkeypatch):
    folder = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(folder / "preferences.json"))
    return folder


@pytest.fixture
def files(tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    made = []
    for name in ("alpha.pdf", "beta.pdf", "gamma.pdf"):
        (folder / name).write_bytes(b"%PDF-1.4\n")   # only its presence is asked
        made.append(str(folder / name))
    return made


@pytest.fixture
def api(make_server, prefs):
    server = make_server()

    def call(method, route="", body=None):
        started = time.monotonic()
        # the body is encoded here, escaped to ASCII: a lone surrogate travels as JSON allows it
        headers = {**server.headers(), "Content-Type": "application/json"}
        got = httpx.request(method, server.url + "/api/recents" + route, timeout=60, headers=headers,
                            content=None if body is None else json.dumps(body).encode("ascii"))
        got.took = time.monotonic() - started
        return got

    return call


def _listed(reply):
    return [(e["path"], e["pinned"]) for e in reply.json()["recents"]]


def _store_text(files):
    return json.dumps({"recents": [
        {"path": files[1], "opened": "2026-11-29T10:00:00", "pinned": False},
        {"path": files[0], "opened": "2026-11-28T10:00:00", "pinned": True}],
        "session": [], "previous": []}, ensure_ascii=False)


def _aside(prefs):
    return sorted(p.name for p in prefs.iterdir() if p.name.startswith("recents.unreadable"))


# ---- point 1: a lock not given back ----------------------------------------------------------------

@pytest.mark.skipif(os.name != "nt", reason="msvcrt.locking, the lock of the window on Windows")
def test_point1_a_reading_gives_up_soon_while_another_holder_keeps_the_lock(api, prefs, files, monkeypatch):
    import msvcrt

    assert api("POST", "/open", {"path": files[0]}).status_code == 200
    monkeypatch.setattr(recents, "LOCK_WAIT", 12.0)   # the patience of a change, never of a reading
    fd = os.open(prefs / "recents.lock", os.O_RDWR | os.O_BINARY)
    try:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)   # what _lock_fd takes: another holder now
        reading = api("GET")
        start = api("POST", "/start", {})
    finally:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        os.close(fd)
    assert (reading.status_code, reading.json()["error"]) == (503, "recents_busy")
    assert reading.took < 6, f"the reading waited {reading.took:.1f} s for the lock"
    assert (start.status_code, start.json()["error"]) == (503, "recents_busy")
    assert start.took < 6, f"the start of a launch waited {start.took:.1f} s for the lock"
    assert _listed(api("GET")) == [(files[0], False)]   # the lock given back: the list again


# ---- point 2: the session keeps only paths of PDF ---------------------------------------------------

def test_point2_the_session_keeps_no_control_character_and_no_file_that_is_not_a_pdf(api, prefs, files):
    folder = os.path.dirname(files[0])
    assert api("POST", "/session", {"paths": [files[1]]}).status_code == 200
    for control in ("a\x07b.pdf", "tab\there.pdf"):   # no name of Windows holds one: refused, as /open
        refused = api("POST", "/session", {"paths": [os.path.join(folder, control), files[0]]})
        assert refused.status_code == 422, f"a path with a control character answered {refused.status_code}"
        assert refused.json()["error"] == "recents_bad_request"
        assert recents.read()["session"] == [files[1]]   # nothing written
    # a file that is not a PDF is no tab of the window: dropped, the others kept
    told = [os.path.join(folder, "notes.txt"), files[0], os.path.join(folder, "BIG.PDF")]
    assert api("POST", "/session", {"paths": told}).status_code == 200
    assert recents.read()["session"] == [files[0], os.path.join(folder, "BIG.PDF")]
    told = [os.path.join(folder, "a\x07b.pdf"), os.path.join(folder, "notes.txt"),
            os.path.join(folder, "tab\there.pdf"), files[0], os.path.join(folder, "BIG.PDF")]
    # a store forged with such paths offers none of them at the next launch
    store = prefs / "recents.json"
    store.write_text(json.dumps({"recents": [], "session": told, "previous": []}), encoding="utf-8")
    previous = api("POST", "/start", {}).json()["previous"]
    assert [p["path"] for p in previous] == [files[0], os.path.join(folder, "BIG.PDF")]


# ---- point 3: a list saved in UTF-16 -------------------------------------------------------------

@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_point3_a_list_saved_in_utf16_is_read(api, prefs, files, encoding):
    prefs.mkdir()
    store = prefs / "recents.json"
    store.write_bytes("\ufeff".encode(encoding) + _store_text(files).encode(encoding))
    assert _listed(api("GET")) == [(files[1], False), (files[0], True)]
    assert api("POST", "/open", {"path": files[2]}).status_code == 200
    assert _listed(api("GET")) == [(files[2], False), (files[1], False), (files[0], True)]
    assert _aside(prefs) == [], "a list saved in UTF-16 was set aside as unreadable"


# ---- point 4: two broken lists, two copies -----------------------------------------------------------

def test_point4_a_second_broken_list_never_replaces_the_copy_of_the_first(api, prefs, files):
    prefs.mkdir()
    store = prefs / "recents.json"
    first = b'{"recents": [{"path": "C:\\\\premier'
    second = b'{"recents": [{"path": "C:\\\\second'
    store.write_bytes(first)
    assert api("POST", "/open", {"path": files[0]}).status_code == 200
    store.write_bytes(second)
    assert api("POST", "/open", {"path": files[1]}).status_code == 200
    kept = sorted(p.read_bytes() for p in prefs.iterdir() if p.name.startswith("recents.unreadable"))
    assert kept == sorted([first, second]), _aside(prefs)
    assert _listed(api("GET")) == [(files[1], False)]
    # « Ne plus garder » deletes every copy set aside
    assert api("POST", "/keep", {"keep": False}).status_code == 200
    assert _aside(prefs) == []


# ---- point 5: half a character in a path ------------------------------------------------------------

def test_point5_a_lone_surrogate_in_a_path_drops_its_entry_only(api, prefs, files):
    prefs.mkdir()
    store = prefs / "recents.json"
    text = _store_text(files)
    broken = text.replace('"recents": [', '"recents": [{"path": "C:\\\\a\\ud800b.pdf", '
                          '"opened": "2026-11-30T10:00:00", "pinned": false}, ', 1)
    broken = broken.replace('"session": []', '"session": ["C:\\\\s\\udc00.pdf"]')
    broken = broken.replace('"previous": []', '"previous": ["C:\\\\p\\ud800.pdf", ' + json.dumps(files[2]) + "]")
    store.write_text(broken, encoding="utf-8")
    reading = api("GET")
    assert reading.status_code == 200, reading.text[:200]
    assert _listed(reading) == [(files[1], False), (files[0], True)]
    assert [p["path"] for p in reading.json()["previous"]] == [files[2]]
    opened = api("POST", "/open", {"path": files[2]})
    assert opened.status_code == 200, opened.text[:200]
    assert _listed(api("GET")) == [(files[2], False), (files[1], False), (files[0], True)]
    # a path told with half a character is refused, never a 500
    told = api("POST", "/open", {"path": "C:\\x\ud800.pdf"})
    assert told.status_code == 422, told.text[:200]
    session = api("POST", "/session", {"paths": ["C:\\x\ud800.pdf", files[0]]})
    assert session.status_code in (200, 422), session.text[:200]
