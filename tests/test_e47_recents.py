"""Step 47: the store and the routes of app/routes/recents.py, and the title of app/window.py.

The files opened from a path are kept most recent first, one entry per file, twenty that are not
pinned at most plus the pinned ones; a file that is gone is flagged, never dropped by itself; the
store holds nothing but paths, dates and pins; the processes of the window share it under a lock;
the probes of the files never hold a reading more than PROBE_WAIT. EDITEUR_PDF_PREFERENCES points
every test at a folder of its own (the store lives next to the preferences), never %APPDATA%.
"""

from __future__ import annotations

import builtins
import io
import json
import logging
import os
import re
import string
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app import __version__
from app.routes import preferences, recents
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROOT = Path(__file__).resolve().parents[1]
TITLE = f"PurePDF v{__version__}"


@pytest.fixture
def store_file(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "sub" / "preferences.json"))
    return tmp_path / "sub" / "recents.json"


@pytest.fixture
def files(tmp_path):
    """Forty small files that exist (never read by the store: any content does)."""
    folder = tmp_path / "docs"
    folder.mkdir()
    made = []
    for i in range(40):
        target = folder / f"fichier {i:02d}.pdf"
        target.write_bytes(b"%PDF-1.4\n")
        made.append(str(target))
    return made


@pytest.fixture
def api(make_server, store_file):
    server = make_server()

    def call(method, route="", body=None, headers=True):
        return httpx.request(method, server.url + "/api/recents" + route, json=body, timeout=20,
                             headers=server.headers() if headers else {})

    return call


def paths_of(reply):
    return [e["path"] for e in reply.json()["recents"]]


# ---- point 1: the list, its order, its bound, its place ------------------------------------------

def test_store_lives_next_to_the_preferences(store_file):
    assert recents.store_path() == store_file
    assert recents.store_path().parent == preferences.preferences_path().parent


def test_missing_or_unreadable_store_is_empty(api, store_file):
    assert api("GET").json() == {"kept": True, "recents": [], "previous": []}
    assert not store_file.parent.exists()  # a reading writes nothing, not even the folder
    store_file.parent.mkdir(parents=True)
    for content in (b"", b"{not json", b"[1, 2]", b'{"recents": "x", "session": 3}', b"\xff\xfe\x00"):
        store_file.write_bytes(content)
        r = api("GET")
        assert r.status_code == 200 and r.json() == {"kept": True, "recents": [], "previous": []}


def test_most_recent_first_without_duplicate(api, files):
    for path in (files[0], files[1], files[2], files[0]):
        assert api("POST", "/open", {"path": path}).status_code == 200
    assert paths_of(api("GET")) == [files[0], files[2], files[1]]
    entry = api("GET").json()["recents"][0]
    assert entry["name"] == "fichier 00.pdf" and entry["folder"] == os.path.dirname(files[0])
    assert entry["pinned"] is False and entry["state"] == "ok"
    assert datetime.fromisoformat(entry["opened"])


def test_same_file_by_another_spelling_is_one_entry(api, files):
    api("POST", "/open", {"path": files[0]})
    api("POST", "/open", {"path": files[0].replace("\\", "/").upper()})
    assert len(paths_of(api("GET"))) == 1


def test_cap_of_twenty(api, files):
    for path in files[:25]:
        api("POST", "/open", {"path": path})
    got = paths_of(api("GET"))
    assert len(got) == recents.MAX_RECENTS == 20
    assert got == list(reversed(files[5:25]))


# ---- point 3: the pinned files, outside the bound -------------------------------------------------

def test_pinned_are_outside_the_bound_of_twenty(api, files):
    for path in files[:3]:
        api("POST", "/open", {"path": path})
        assert api("POST", "/pin", {"path": path, "pinned": True}).status_code == 200
    for path in files[3:30]:
        api("POST", "/open", {"path": path})
    entries = api("GET").json()["recents"]
    pinned = [e["path"] for e in entries if e["pinned"]]
    others = [e["path"] for e in entries if not e["pinned"]]
    assert sorted(pinned) == sorted(files[:3])
    assert others == list(reversed(files[10:30])) and len(others) == 20
    # opened again, a pinned file keeps its pin; unpinned, it is one of the twenty again
    api("POST", "/open", {"path": files[0]})
    first = api("GET").json()["recents"][0]
    assert (first["path"], first["pinned"]) == (files[0], True)
    api("POST", "/pin", {"path": files[1], "pinned": False})
    entries = api("GET").json()["recents"]
    assert [e["path"] for e in entries if e["pinned"]] == [files[0], files[2]]
    assert len([e for e in entries if not e["pinned"]]) == 20


def test_b01_unpinning_after_twenty_openings_keeps_the_file_and_drops_the_oldest(store_file, files, monkeypatch):
    """Defect B01: the file just unpinned goes back among the recents at its date, the bound of
    twenty stays true, and the oldest of the others leaves; a pin past MAX_PINNED drops nothing."""
    recents.record_open(files[0])
    recents.set_pinned(files[0], True)
    for path in files[1:21]:
        recents.record_open(path)
    store = recents.set_pinned(files[0], False)
    paths = [e["path"] for e in store["recents"]]
    assert paths[-1] == files[0] and not store["recents"][-1]["pinned"]
    assert paths == [*reversed(files[2:21]), files[0]]   # files[1], the oldest of the others, left
    assert [e["path"] for e in recents.read()["recents"]] == paths
    # every other gesture of the list keeps every file the user did not take off
    recents.set_pinned(files[5], True)
    recents.set_pinned(files[5], False)
    assert sorted(e["path"] for e in recents.read()["recents"]) == sorted(paths)
    recents.remove(files[7])
    assert sorted(e["path"] for e in recents.read()["recents"]) == sorted(set(paths) - {files[7]})
    # a pin asked when MAX_PINNED files are pinned changes nothing and drops no one
    monkeypatch.setattr(recents, "MAX_PINNED", 2)
    recents.set_pinned(files[10], True)
    recents.set_pinned(files[11], True)
    before = recents.read()["recents"]
    after = recents.set_pinned(files[12], True)["recents"]
    assert after == before and not next(e for e in after if e["path"] == files[12])["pinned"]


# ---- point 2: remove, clear --------------------------------------------------------------------

def test_remove_one_entry(api, files):
    for path in files[:3]:
        api("POST", "/open", {"path": path})
    assert paths_of(api("POST", "/remove", {"path": files[1]})) == [files[2], files[0]]
    assert paths_of(api("POST", "/remove", {"path": files[9]})) == [files[2], files[0]]  # unknown: no error


def test_clear_keeps_the_pinned_and_cannot_take_them(api, files):
    for path in files[:4]:
        api("POST", "/open", {"path": path})
    api("POST", "/pin", {"path": files[1], "pinned": True})
    assert paths_of(api("POST", "/clear", {})) == [files[1]]
    refused = api("POST", "/clear", {"pinned": True})
    assert refused.status_code == 422 and refused.json()["error"] == "recents_bad_request"
    assert paths_of(api("GET")) == [files[1]]
    assert paths_of(api("POST", "/remove", {"path": files[1]})) == []  # its own button


# ---- point 4: a file gone, a share that does not answer ------------------------------------------

def test_missing_file_is_flagged_and_kept(api, files, tmp_path):
    api("POST", "/open", {"path": files[0]})
    api("POST", "/open", {"path": files[1]})
    (tmp_path / "docs" / "fichier 00.pdf").unlink()
    entries = api("GET").json()["recents"]
    assert [(e["path"], e["state"]) for e in entries] == [(files[1], "ok"), (files[0], "missing")]
    assert api("POST", "/check", {"path": files[0]}).json() == {"state": "missing"}
    assert api("POST", "/check", {"path": files[1]}).json() == {"state": "ok"}
    assert paths_of(api("POST", "/remove", {"path": files[0]})) == [files[1]]


def test_a_path_that_is_no_file_is_not_remembered(api, files, tmp_path, store_file):
    assert api("POST", "/open", {"path": str(tmp_path / "docs" / "absent.pdf")}).json() == {"kept": True}
    assert api("POST", "/open", {"path": str(tmp_path / "docs")}).json() == {"kept": True}  # a folder
    assert paths_of(api("GET")) == []
    assert not store_file.exists()


def _absent_drive() -> str | None:
    for letter in reversed(string.ascii_uppercase):
        if not os.path.exists(letter + ":\\"):
            return letter + ":"
    return None


@pytest.mark.skipif(os.name != "nt", reason="drive letters are of Windows")
def test_a_volume_that_is_absent_is_unreachable_not_missing(files):
    drive = _absent_drive()
    if drive is None:
        pytest.skip("every drive letter is taken")
    gone = drive + "\\dossier\\rapport.pdf"
    assert recents.probe(gone) == "unreachable"
    assert recents.probe(files[0]) == "ok"
    assert recents.probe(str(Path(files[0]).with_name("absent.pdf"))) == "missing"


def test_a_probe_that_hangs_never_holds_the_list(api, files, monkeypatch):
    """A share that does not answer: os.path.isfile waits tens of seconds. The probe is replaced
    by one that waits as long; no network address is used."""
    slow = files[1]
    release = threading.Event()
    calls = []
    real = recents.probe

    def probe(path):
        calls.append(path)
        if path == slow:
            release.wait(30)
        return real(path)

    monkeypatch.setattr(recents, "probe", probe)
    try:
        api("POST", "/open", {"path": files[0]})
        api("POST", "/open", {"path": slow})          # remembered: it was just opened
        # the wait on the files is PROBE_WAIT (under a second), whatever the share does; the
        # bounds of the replies leave room to a loaded PC, far under the 30 s of the share
        assert recents.PROBE_WAIT < 1
        start = time.monotonic()
        assert recents.states([files[0], slow]) == {files[0]: "ok", slow: "unreachable"}
        assert time.monotonic() - start < recents.PROBE_WAIT + 0.5
        for _ in range(3):
            start = time.monotonic()
            entries = api("GET").json()["recents"]
            spent = time.monotonic() - start
            assert spent < 3, f"the list waited {spent:.2f} s for a probe"
            assert [(e["path"], e["state"]) for e in entries] == [(slow, "unreachable"), (files[0], "ok")]
        start = time.monotonic()
        assert api("POST", "/check", {"path": slow}).json() == {"state": "unreachable"}
        assert time.monotonic() - start < 3
        # one probe of the slow path at a time, whatever the number of readings
        assert calls.count(slow) == 1
    finally:
        release.set()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and api("GET").json()["recents"][0]["state"] != "ok":
        time.sleep(0.05)
    assert api("GET").json()["recents"][0]["state"] == "ok"  # the share is back


def test_probes_run_in_parallel(monkeypatch, store_file, files):
    def probe(path):
        time.sleep(0.4)
        return "ok"

    monkeypatch.setattr(recents, "probe", probe)
    start = time.monotonic()
    got = recents.states(files[:15])
    assert set(got.values()) == {"ok"}
    assert time.monotonic() - start < 1.5  # fifteen probes of 0.4 s, all at once


# ---- bodies, token -------------------------------------------------------------------------------

@pytest.mark.parametrize("route, body", [
    ("/open", None), ("/open", {}), ("/open", {"path": 3}), ("/open", {"path": ""}),
    ("/open", {"path": "relatif.pdf"}), ("/open", {"path": "C:\\a.pdf", "extra": 1}),
    ("/open", {"path": "C:\\" + "a" * 5000 + ".pdf"}),
    ("/pin", {"path": "C:\\a.pdf"}), ("/pin", {"path": "C:\\a.pdf", "pinned": "oui"}),
    ("/remove", {"chemin": "C:\\a.pdf"}), ("/clear", {"pinned": True}), ("/clear", [1]),
    ("/session", {"paths": "C:\\a.pdf"}), ("/session", {"paths": ["relatif.pdf"]}), ("/session", {}),
    ("/check", {}), ("/start", {"x": 1}), ("/keep", {}), ("/keep", {"keep": "non"}),
])
def test_bad_bodies_are_refused_and_write_nothing(api, store_file, route, body):
    r = api("POST", route, body)
    assert r.status_code == 422 and r.json()["error"] == "recents_bad_request"
    assert not store_file.exists()


def test_token_is_required(api, files, store_file):
    assert api("GET", headers=False).status_code in (401, 403)
    assert api("POST", "/open", {"path": files[0]}, headers=False).status_code in (401, 403)
    assert not store_file.exists()


# ---- point 7: the session ------------------------------------------------------------------------

def test_session_is_told_then_offered_at_the_next_start(api, files, tmp_path):
    assert api("POST", "/session", {"paths": [files[3], files[4], files[3]]}).json() == {"kept": True}
    r = api("GET")
    assert r.json()["recents"] == [] and r.json()["previous"] == []  # a session is not an opening
    assert recents.read()["session"] == [files[3], files[4]]
    # the next launch: the session left becomes the one offered, in its order
    (tmp_path / "docs" / "fichier 04.pdf").unlink()
    previous = api("POST", "/start", {}).json()["previous"]
    assert [(s["name"], s["state"]) for s in previous] == [("fichier 03.pdf", "ok"), ("fichier 04.pdf", "missing")]
    assert recents.read()["session"] == []
    # « Effacer la liste » leaves the session offered
    api("POST", "/open", {"path": files[0]})
    api("POST", "/clear", {})
    assert len(api("GET").json()["previous"]) == 2
    # a launch closed with no tab open offers nothing at the one after
    assert api("POST", "/start", {}).json()["previous"] == []


# ---- what the store holds, what it never does ----------------------------------------------------

def test_store_holds_only_paths_dates_and_pins(api, files, store_file):
    for path in files[:3]:
        api("POST", "/open", {"path": path})
    api("POST", "/pin", {"path": files[0], "pinned": True})
    api("POST", "/session", {"paths": files[:2]})
    stored = json.loads(store_file.read_text(encoding="utf-8"))
    assert set(stored) == {"recents", "session", "previous"}
    assert stored["session"] == files[:2] and stored["previous"] == []
    for entry in stored["recents"]:
        assert set(entry) == {"path", "opened", "pinned"}
        assert entry["path"] in files and isinstance(entry["pinned"], bool)
        assert datetime.fromisoformat(entry["opened"])
    assert b"%PDF" not in store_file.read_bytes()
    # no temporary file left; the lock file is empty
    assert sorted(p.name for p in store_file.parent.iterdir()) == ["recents.json", "recents.lock"]
    assert (store_file.parent / "recents.lock").read_bytes() == b""


def test_unknown_parts_of_a_store_are_dropped(store_file, files):
    store_file.parent.mkdir(parents=True)
    store_file.write_text(json.dumps({
        "recents": [{"path": files[0], "opened": "2026-11-27T10:00:00", "pinned": True, "content": "secret"},
                    {"path": "relatif.pdf", "opened": "2026-11-27T10:00:00"},
                    {"path": files[1], "opened": "pas une date"}, "x", None],
        "session": [files[2], 4, "relatif.pdf"], "previous": "x", "other": {"a": 1}}), encoding="utf-8")
    assert recents.read() == {
        "recents": [{"path": files[0], "opened": "2026-11-27T10:00:00", "pinned": True}],
        "session": [files[2]], "previous": []}


def test_record_open_dates_the_opening(store_file, files):
    then = datetime(2026, 11, 27, 9, 30, 0)
    recents.record_open(files[0], now=then)
    recents.record_open(files[1], now=then + timedelta(days=1))
    recents.record_open(files[0], now=then + timedelta(days=2))
    assert [(e["path"], e["opened"]) for e in recents.read()["recents"]] == [
        (files[0], "2026-11-29T09:30:00"), (files[1], "2026-11-28T09:30:00")]


def test_no_file_of_the_list_is_ever_opened(store_file, files, monkeypatch):
    listed = {os.path.normcase(p) for p in files[:5]}
    opened = []

    def watch(real):
        def wrapper(file, *args, **kwargs):
            if isinstance(file, (str, os.PathLike)) and os.path.normcase(os.fspath(file)) in listed:
                opened.append(os.fspath(file))
            return real(file, *args, **kwargs)
        return wrapper

    monkeypatch.setattr(builtins, "open", watch(builtins.open))
    monkeypatch.setattr(io, "open", watch(io.open))
    monkeypatch.setattr(os, "open", watch(os.open))
    for path in files[:5]:
        recents.record_open(path)
    recents.set_pinned(files[0], True)
    recents.set_session(files[:3])
    recents.described()
    recents.states(files[:5])
    recents.start_session()
    recents.described()
    assert opened == []


def test_no_path_reaches_a_log_nor_a_message(api, files, monkeypatch, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    api("POST", "/open", {"path": files[0]})
    api("POST", "/pin", {"path": files[0], "pinned": True})
    api("POST", "/session", {"paths": [files[0]]})
    api("POST", "/start", {})
    api("GET")

    def refuse(tmp, target):
        raise OSError(13, "Access is denied", str(target))

    monkeypatch.setattr(recents, "replace_flushed", refuse)
    failed = api("POST", "/open", {"path": files[1]})
    assert failed.status_code == 422 and failed.json()["error"] == "recents_write_failed"
    out, err = capfd.readouterr()
    said = failed.text + out + err + caplog.text
    folder = os.path.dirname(files[0])
    for secret in (folder, folder.replace("\\", "\\\\"), "fichier 01", str(recents.folder())):
        assert secret not in said, secret
    # the sources: no console, no print, no logging
    script = (ROOT / "app" / "static" / "recents.js").read_text(encoding="utf-8")
    assert not re.search(r"console\s*\.\s*\w+\s*\(", script)
    source = (ROOT / "app" / "routes" / "recents.py").read_text(encoding="utf-8")
    assert "print(" not in source and "logging" not in source and "logger" not in source


def test_write_failure_is_a_known_error(store_file, files, monkeypatch):
    from app.engine.document import DocumentError

    def refuse(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(recents, "replace_flushed", refuse)
    with pytest.raises(DocumentError) as caught:
        recents.record_open(files[0])
    assert caught.value.code == "recents_write_failed"
    assert not store_file.exists()
    assert sorted(p.name for p in store_file.parent.iterdir()) == ["recents.lock"]


# ---- point 6: several processes write the list at once -------------------------------------------

WORKER = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
from app.routes import recents
paths = sys.argv[4:]
open(sys.argv[3], "w").close()                       # ready
while not os.path.exists(sys.argv[2]):               # all start together
    pass
for turn in range(4):
    for path in paths:
        recents.record_open(path)
        recents.set_pinned(path, True)
        recents.read()
"""


def test_processes_that_write_at_once_lose_nothing(store_file, files, tmp_path):
    """Six processes (the children of six tabs) open and pin their own files at once: the store
    stays valid JSON and keeps every entry (pinned: outside the bound of twenty)."""
    script = tmp_path / "worker.py"
    script.write_text(WORKER, encoding="utf-8")
    go = tmp_path / "go"
    groups = [files[i * 6:(i + 1) * 6] for i in range(6)]
    procs, ready = [], []
    for i, group in enumerate(groups):
        flag = tmp_path / f"ready-{i}"
        ready.append(flag)
        procs.append(subprocess.Popen([sys.executable, str(script), str(ROOT), str(go), str(flag), *group],
                                      env=dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p)), stdout=subprocess.PIPE, stderr=subprocess.PIPE))
    deadline = time.monotonic() + 60
    while not all(f.exists() for f in ready):
        assert time.monotonic() < deadline, "the workers did not start"
        assert all(p.poll() is None for p in procs), [p.communicate() for p in procs if p.poll() is not None]
        time.sleep(0.05)
    go.write_text("")
    for proc in procs:
        out, err = proc.communicate(timeout=120)
        assert proc.returncode == 0, err.decode("utf-8", "replace")
    stored = json.loads(store_file.read_text(encoding="utf-8"))
    assert sorted(e["path"] for e in stored["recents"]) == sorted(files[:36])
    assert all(e["pinned"] for e in stored["recents"])
    assert sorted(p.name for p in store_file.parent.iterdir()) == ["recents.json", "recents.lock"]


def test_threads_that_overlap_lose_nothing(store_file, files):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs = [pool.submit(recents.record_open, path) for path in files[:12]]
        jobs.append(pool.submit(recents.set_session, files[20:22]))
        for job in jobs:
            job.result()
    store = recents.read()
    assert sorted(e["path"] for e in store["recents"]) == sorted(files[:12])
    assert store["session"] == files[20:22]


# ---- point 9: no longer keep the list ------------------------------------------------------------

def test_no_longer_keeping_deletes_and_writes_nothing_until_asked(api, files, store_file):
    api("POST", "/open", {"path": files[0]})
    api("POST", "/pin", {"path": files[0], "pinned": True})
    api("POST", "/session", {"paths": [files[0]]})
    off = api("POST", "/keep", {"keep": False}).json()
    assert off == {"kept": False, "recents": [], "previous": []}
    assert not store_file.exists()
    marker = store_file.parent / "recents.off"
    assert marker.exists() and marker.read_bytes() == b""
    # nothing is written any more, by any route, the session included
    for route, body in (("/open", {"path": files[1]}), ("/session", {"paths": [files[1]]}),
                        ("/start", {}), ("/pin", {"path": files[1], "pinned": True})):
        assert api("POST", route, body).json() in (off, {"kept": False})
        assert not store_file.exists()
    assert recents.read() == {"recents": [], "session": [], "previous": []}
    # the choice is kept by the marker alone (a new process reads the same folder)
    probe = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]);"
                            "from app.routes import recents; print(recents.kept())", str(ROOT)],
                           capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p)), timeout=60)
    assert probe.stdout.strip() == "False", probe.stderr
    # kept again: the list starts empty and fills again
    assert api("POST", "/keep", {"keep": True}).json() == {"kept": True, "recents": [], "previous": []}
    assert not marker.exists()
    api("POST", "/open", {"path": files[1]})
    assert paths_of(api("GET")) == [files[1]]


# ---- point 8: the title of the window ------------------------------------------------------------

def test_window_title_is_composed_and_cleaned():
    from app import window

    assert window.TITLE == TITLE
    assert window.window_title() == TITLE
    assert window.window_title("") == TITLE and window.window_title("  \x00\t ") == TITLE
    assert window.window_title("rapport.pdf") == f"rapport.pdf : {TITLE}"
    assert window.window_title("rapport.pdf", True) == f"rapport.pdf (modifié) : {TITLE}"
    assert window.window_title("rapport.pdf", "yes") == f"rapport.pdf : {TITLE}"  # only true marks it
    assert window.window_title(3) == TITLE and window.window_title(None, True) == TITLE
    dirty = "a\r\nb\x07c\u202ed\u200be\x7f.pdf"
    assert window.window_title(dirty) == f"a b c d e .pdf : {TITLE}"
    long = window.window_title("x" * 5000 + ".pdf", True)
    assert long == "x" * (window.TITLE_NAME_MAX - 1) + "…" + f" (modifié) : {TITLE}"
    for title in (window.window_title("a.pdf", True), long, window.window_title()):
        assert " - " not in title and "\u2013" not in title and "\u2014" not in title


def test_title_of_reads_only_the_state_of_the_tab():
    from app import window

    assert window.title_of('{"name": "a.pdf", "modified": true}') == f"a.pdf (modifié) : {TITLE}"
    assert window.title_of({"name": "a.pdf"}) == f"a.pdf : {TITLE}"
    assert window.title_of("{}") == TITLE
    assert window.title_of(None) is None and window.title_of("not json") is None
    assert window.title_of('"Mon titre à moi"') is None  # a bare text is not a state


def test_follow_title_sets_the_title_at_each_change_only():
    from app import window

    answers = iter(['{}', '{"name": "a.pdf"}', '{"name": "a.pdf"}', '{"name": "a.pdf", "modified": true}',
                    None, '{"name": "b.pdf"}', '{}'])
    set_to = []

    class Window:
        def evaluate_js(self, script):
            assert script == window.TITLE_SCRIPT
            value = next(answers, StopIteration)
            if value is StopIteration:
                raise RuntimeError("page gone")
            return value

        def set_title(self, title):
            set_to.append(title)

    turns = iter(range(9))
    window.follow_title(Window(), lambda: next(turns, None) is None, every=0)
    assert set_to == [f"a.pdf : {TITLE}", f"a.pdf (modifié) : {TITLE}", f"b.pdf : {TITLE}", TITLE]


def test_the_title_follows_from_the_window_once_loaded():
    source = (ROOT / "app" / "window.py").read_text(encoding="utf-8")
    assert "target=follow_title" in source
    assert "Editor.tabs.title()" in source  # read from the host page, the top document
    script = (ROOT / "app" / "static" / "onglets.js").read_text(encoding="utf-8")
    assert "title: () =>" in script
