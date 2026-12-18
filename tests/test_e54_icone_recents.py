"""Step 54, points 6 to 8: the list of the icon (Jump List of Windows) follows the recent files of step 47.

Every route of ``/api/recents`` that changes the list (an opening, a pin, « Retirer », « Effacer la
liste », « Ne plus garder ») writes the list of the icon again from the list itself: the pinned
first, then the others, at most ten, paths only. No test reaches Windows (point 10): ``commit``, the
call to Windows, is replaced by a recorder, and an autouse guard makes the real call fail the test
if anything ever reaches it. ``active`` is false under every test (they all have their own
preferences); the tests that check the mirror turn it on by hand, with the recorder in place.
"""

from __future__ import annotations

import sys
import threading
import time
import types

import httpx
import pytest

from app import icone_recents, window as appwin
from app.routes import recents
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder


@pytest.fixture(autouse=True)
def never_the_real_list(monkeypatch):
    def refused(*_a, **_k):
        raise AssertionError("a test reached the list of the icon of Windows")

    monkeypatch.setattr(icone_recents, "_commit_to_windows", refused)
    monkeypatch.setattr(icone_recents, "commit", refused)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "sub" / "preferences.json"))
    return tmp_path / "sub" / "recents.json"


@pytest.fixture
def files(tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    made = []
    for i in range(14):
        target = folder / f"fichier {i:02d}.pdf"
        target.write_bytes(b"%PDF-1.4\n")
        made.append(str(target))
    return made


@pytest.fixture
def recorded(monkeypatch, store):
    """The list of the icon turned on, its writings recorded instead of sent to Windows."""
    seen: list[tuple[str, list]] = []
    lock = threading.Lock()

    def record(app_id, items):
        with lock:
            seen.append((app_id, list(items)))

    monkeypatch.setattr(icone_recents, "active", lambda: True)
    monkeypatch.setattr(icone_recents, "commit", record)
    return seen


@pytest.fixture
def api(make_server, store):
    server = make_server()

    def call(route="", body=None):
        reply = httpx.request("GET" if body is None else "POST", server.url + "/api/recents" + route,
                              json=body, headers=server.headers(), timeout=20)
        assert reply.status_code == 200, reply.text
        return reply

    return call


def last_paths(seen, wait=5.0, expected=None):
    """The paths of the last writing of the list of the icon, once it equals ``expected``."""
    end = time.monotonic() + wait
    while True:
        got = [item.path for item in seen[-1][1]] if seen else None
        if expected is None and got is not None or got == expected or time.monotonic() > end:
            return got
        time.sleep(0.02)


# ---- the items -----------------------------------------------------------------------------------------

def test_items_put_the_pinned_first_and_keep_ten():
    entries = [{"path": f"C:\\d\\f{i}.pdf", "pinned": i in (5, 12)} for i in range(14)]
    items = icone_recents.items_of(entries)
    assert [i.path for i in items] == ["C:\\d\\f5.pdf", "C:\\d\\f12.pdf"] + [f"C:\\d\\f{i}.pdf" for i in (0, 1, 2, 3, 4, 6, 7, 8)]
    assert items[0].title == "f5.pdf"
    assert all(item.arguments.endswith('"' + item.path + '"') for item in items)


def test_items_hold_paths_only_never_a_password():
    entries = [{"path": "C:\\d\\a.pdf", "pinned": False, "password": "secret", "opened": "2026-11-30"},
               {"path": 'C:\\d\\"b.pdf', "pinned": False}, {"path": ""}, {"nothing": 1}, "C:\\x.pdf", None]
    items = icone_recents.items_of(entries)
    assert [i.path for i in items] == ["C:\\d\\a.pdf"]
    assert "secret" not in repr(items)


def test_the_command_of_an_item_opens_the_file_in_the_editor(monkeypatch, tmp_path):
    program, arguments, folder = icone_recents.launch_command("C:\\d\\a b.pdf")
    assert arguments == '-E -s -m app "C:\\d\\a b.pdf"'
    assert (icone_recents.Path(folder) / "app" / "__main__.py").is_file()
    exe = tmp_path / "EditeurPDF.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    assert icone_recents.launch_command("C:\\d\\a b.pdf") == (str(exe), '"C:\\d\\a b.pdf"', str(tmp_path))


def test_the_list_of_the_icon_is_off_under_other_preferences(store):
    assert not icone_recents.active()
    assert icone_recents.refresh() is None


# ---- the mirror of the list of recent files ------------------------------------------------------------

def test_every_change_of_the_list_writes_the_list_of_the_icon_again(recorded, api, files):
    api("/open", {"path": files[0]})
    assert last_paths(recorded, expected=[files[0]]) == [files[0]]
    api("/open", {"path": files[1]})
    assert last_paths(recorded, expected=[files[1], files[0]]) == [files[1], files[0]]
    api("/pin", {"path": files[0], "pinned": True})
    assert last_paths(recorded, expected=[files[0], files[1]]) == [files[0], files[1]]
    api("/open", {"path": files[2]})
    api("/remove", {"path": files[1]})
    assert last_paths(recorded, expected=[files[0], files[2]]) == [files[0], files[2]]
    api("/clear", {})  # « Effacer la liste »: the pinned file stays
    assert last_paths(recorded, expected=[files[0]]) == [files[0]]
    api("/keep", {"keep": False})  # « Ne plus garder »: nothing left
    assert last_paths(recorded, expected=[]) == []
    assert {app_id for app_id, _items in recorded} == {icone_recents.APP_ID}
    assert [i.path for i in icone_recents.items_of(recents.read()["recents"])] == []


def test_a_reading_and_the_session_never_write_the_list_of_the_icon(recorded, api, files):
    api("/open", {"path": files[0]})
    assert last_paths(recorded, expected=[files[0]]) == [files[0]]
    time.sleep(0.3)
    count = len(recorded)
    api("")
    api("/session", {"paths": [files[1]]})
    time.sleep(0.5)
    assert len(recorded) == count


def test_a_failure_of_windows_fails_nothing_and_says_nothing(monkeypatch, api, store, files, caplog):
    monkeypatch.setattr(icone_recents, "active", lambda: True)
    tried = []

    def broken(app_id, items):
        tried.append(items)
        raise OSError("the lists of recent items are turned off")

    monkeypatch.setattr(icone_recents, "commit", broken)
    caplog.set_level("WARNING")
    assert api("/open", {"path": files[0]}).json() == {"kept": True}
    end = time.monotonic() + 5
    while not tried and time.monotonic() < end:
        time.sleep(0.02)
    assert tried and [r for r in caplog.records if r.name == icone_recents.__name__] == []
    assert recents.read()["recents"][0]["path"] == files[0]


def test_a_list_of_the_icon_with_ten_items_at_most(recorded, api, files):
    for path in files:
        api("/open", {"path": path})
    expected = list(reversed(files))[:icone_recents.MAX_ITEMS]
    assert last_paths(recorded, expected=expected) == expected


# ---- one identity --------------------------------------------------------------------------------------

def test_the_window_takes_the_identity_of_the_list_only_with_the_real_preferences(monkeypatch, store):
    given = []
    fake = types.SimpleNamespace(shell32=types.SimpleNamespace(
        SetCurrentProcessExplicitAppUserModelID=lambda app_id: given.append(app_id) or 0))
    import ctypes

    monkeypatch.setattr(ctypes, "windll", fake, raising=False)
    appwin.take_identity()
    assert given == []  # a test, a probe: never the identity of the application of the user
    monkeypatch.setattr(icone_recents, "active", lambda: True)
    appwin.take_identity()
    assert given == [icone_recents.APP_ID]
