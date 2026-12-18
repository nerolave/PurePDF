"""Step 44: the children of the tables and of the OCR are ended at rest, and start again alone.

A child at rest (nothing given to it, running or waiting, for ``selection.IDLE_AFTER`` seconds) is
ended and its memory given back; the next call starts another one and gives the same answer. The
tests set the delay to a short value (monkeypatch), never wait for the real one, and count the
children of this process, which holds the engine as the server does (recette 44, points 1 to 9).

The functions given to a child are defined here, at the top of the module: a child started by
spawn finds them by the name of this module (as tests/test_e34_*.py does), a monkeypatch of this
process never crosses into it.
"""

from __future__ import annotations

import hashlib
import os
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import TimeoutError as Late
from pathlib import Path

import psutil
import pymupdf
import pytest

from app.engine import document, ocr, selection
from fixtures import e05_pdfs
from fixtures import e33_pdfs as F33
from fixtures import e41_pdfs as F41

ROOT = Path(__file__).resolve().parents[1]
SHORT = 0.5  # the delay of rest in these tests, in seconds
SMALL = (300, 424)


# ---- run in a child ---------------------------------------------------------------------------

def _slow_pid(seconds: float) -> int:
    time.sleep(seconds)
    return os.getpid()


def _fake_child_read(data: bytes, tessdata: str) -> dict:
    """A deterministic OCR, run in the child of the reading: words drawn from the digest of the
    pixels of the page, tables from its lines (as tests/test_e41_lecture_gardee.py)."""
    with pymupdf.open("pdf", data) as doc:
        page = doc[0]
        rect = page.rect
        pix = page.get_pixmap(dpi=ocr.DPI, colorspace=pymupdf.csGRAY, alpha=False, annots=False)
    sx, sy = rect.width / pix.width, rect.height / pix.height
    grids, _ = selection._scan_grids(pix)
    digest = hashlib.sha1(pix.samples).hexdigest()
    words = [((20.0, 20.0, 120.0, 34.0), "w" + digest[:8]), ((20.0, 40.0, 120.0, 54.0), "v" + digest[8:16])]
    return {"words": words,
            "grids": [{"xs": [x * sx for x in g["xs"]], "ys": [y * sy for y in g["ys"]]} for g in grids]}


# ---- helpers ----------------------------------------------------------------------------------

def _children() -> set[int]:
    return {p.pid for p in psutil.Process().children(recursive=True)}


def _pids(kind: str) -> set[int]:
    with selection._pool_guard:
        pool = selection._pools.get(kind)
        return set((pool._processes or {}).keys()) if pool is not None else set()


def _ended(pids: set[int], timeout: float = 20.0) -> bool:
    """Whether every process of pids is gone from the children of this process within timeout."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not pids & _children():
            return True
        time.sleep(0.05)
    return False


def _at_rest(kind: str, timeout: float = SHORT + 10.0) -> bool:
    """Whether the child of kind is taken out at rest within timeout."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        with selection._pool_guard:
            if kind not in selection._pools and kind not in selection._timers:
                return True
        time.sleep(0.05)
    return False


def _open(data: bytes, name: str = "e44.pdf") -> None:
    document.close()
    document.open_bytes(data, name=name)
    selection._tables_cache.clear()


@pytest.fixture
def rest(monkeypatch):
    """A short delay of rest, the children counted from none, and none left after the test.
    Returns the list of the children started (one entry per call of _spawn_context at a start)."""
    selection._end_children()
    monkeypatch.setattr(selection, "IDLE_AFTER", SHORT, raising=False)
    started: list[int] = []
    real = selection._spawn_context

    def counted():
        started.append(1)
        return real()

    monkeypatch.setattr(selection, "_spawn_context", counted)
    yield started
    selection._end_children()
    document.close()


@pytest.fixture
def scan_reads(monkeypatch):
    """The OCR of the child of the reading: the real one when its languages are found above
    tests/, else the deterministic one above, run in the same child (``_apart("read", ...)``)."""
    folder = e05_pdfs.tessdata_dir()
    if folder is not None:
        monkeypatch.setenv(ocr.ENV, str(folder))
        return "real"
    monkeypatch.setattr(selection, "_read_apart",
                        lambda data, tessdata: selection._apart("read", _fake_child_read, data, tessdata))
    monkeypatch.setattr(ocr, "status", lambda: {"available": True, "folder": "fake", "missing": [],
                                                "variable": None})
    return "fake"


def _forget_reads() -> None:
    for read in selection._reads.values():
        read["doc"].close()
    selection._reads.clear()
    selection._tables_cache.clear()


# ---- points 1 and 2: a child at rest is ended ------------------------------------------------

def test_the_child_of_the_tables_ends_at_rest(rest):
    _open(F33.table_pdf("lined"))
    assert selection.tables(0)["tables"], "precondition: the page has a table"
    pids = _pids("tables")
    assert pids and pids <= _children(), "precondition: the child of the tables runs"
    assert _at_rest("tables"), "the child of the tables is still kept after the delay of rest"
    assert _ended(pids), f"the child of the tables {pids} still runs after the delay of rest"


def test_the_child_of_the_ocr_ends_at_rest(rest, scan_reads):
    _open(F41.scan_pdf(1, size=SMALL), name="scan.pdf")
    assert selection.layer(0)["scan"] == "pending", "precondition: the page is a scan to read"
    assert selection.read_scan(0)["words"], "precondition: the OCR gives words"
    pids = _pids("read")
    assert pids and pids <= _children(), "precondition: the child of the OCR runs"
    assert _at_rest("read"), "the child of the OCR is still kept after the delay of rest"
    assert _ended(pids), f"the child of the OCR {pids} still runs after the delay of rest"


def test_the_real_delay_of_rest_is_thirty_seconds_at_least():
    assert getattr(selection, "IDLE_AFTER", 0) >= 30


# ---- point 4: a call running or waiting is never cut -----------------------------------------

def test_a_call_longer_than_the_delay_and_one_waiting_behind_it_are_not_cut(rest):
    got: dict = {}
    long = threading.Thread(target=lambda: got.update(long=selection._apart("tables", _slow_pid, 4 * SHORT)))
    long.start()
    time.sleep(SHORT / 5)
    got["waiting"] = selection._apart("tables", os.getpid)  # given while the long call runs
    long.join(60)
    assert not long.is_alive()
    assert got["long"] == got["waiting"], "the child was ended while a call was given to it"
    assert got["long"] in _children()
    assert _at_rest("tables") and _ended({got["long"]}), "the child is not ended once at rest"


# ---- point 5: the exit of the server ends the children and their timers -----------------------

def test_the_end_of_the_children_cancels_their_timers_of_rest(rest):
    pid = selection._apart("tables", os.getpid)
    with selection._pool_guard:
        timer = selection._timers.get("tables")
    assert timer is not None and timer.daemon, "the timer of rest is a daemon thread"
    selection._end_children()
    assert not selection._pools and not selection._timers
    timer.join(5)
    assert not timer.is_alive()
    assert _ended({pid})


SERVER = """
from app.engine import selection
import os
if __name__ == "__main__":
    selection.IDLE_AFTER = 600
    selection._apart("tables", os.getpid)
    selection._apart("read", os.getpid)
    print("children started")
"""


def test_the_server_exits_at_once_with_its_timers_of_rest_pending(tmp_path):
    """Python waits for every thread that is not a daemon before its exit handlers: a timer of
    rest that is not one would hold the exit of the server for the whole delay."""
    script = tmp_path / "server.py"
    script.write_text(SERVER, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT)] + [p for p in sys.path if p]))
    run = subprocess.run([sys.executable, str(script)], cwd=ROOT, env=env, capture_output=True,
                         text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    assert "children started" in run.stdout, run.stdout + run.stderr
    assert "Exception ignored" not in run.stderr, run.stderr


# ---- point 6: after a rest, the same answer as before -----------------------------------------

def test_the_tables_after_a_rest_are_those_of_the_first_child(rest):
    _open(F33.table_pdf("merged"))
    first = selection.tables(0)
    assert first["tables"] and len(rest) == 1
    assert _at_rest("tables")
    selection._tables_cache.clear()  # the page asked again as if never analysed
    again = selection.tables(0)
    assert len(rest) == 2, "the child of the tables was not started again"
    assert again == first


def test_the_table_saved_after_a_rest_is_the_same(rest, tmp_path):
    _open(F33.table_pdf("lined"))
    selection.save_table(0, 1, str(tmp_path / "first.csv"))
    assert _at_rest("tables")
    selection._tables_cache.clear()
    selection.save_table(0, 1, str(tmp_path / "again.csv"))
    assert len(rest) == 2, "the child of the tables was not started again"
    assert (tmp_path / "again.csv").read_bytes() == (tmp_path / "first.csv").read_bytes()


def test_the_read_of_a_scan_after_a_rest_is_the_same(rest, scan_reads):
    _open(F41.scan_pdf(1, size=SMALL), name="scan.pdf")
    first = selection.read_scan(0)
    first_tables = selection.tables(0)
    assert first["words"] and first_tables["tables"]
    assert _at_rest("read")
    _forget_reads()
    again = selection.read_scan(0)
    assert len(rest) == 2, "the child of the OCR was not started again"
    assert again == first
    assert selection.tables(0) == first_tables


# ---- point 7: calls that cross the stops -----------------------------------------------------

def test_calls_crossing_the_stops_all_get_their_answer_and_one_child_at_most_lives(rest, monkeypatch):
    monkeypatch.setattr(selection, "IDLE_AFTER", 0.05, raising=False)
    pick = random.Random(44)
    answers: list[int] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def call(delay: float) -> None:
        time.sleep(delay)
        try:
            pid = selection._apart("tables", os.getpid)
            with lock:
                answers.append(pid)
        except BaseException as e:  # noqa: BLE001 - every failure is counted
            with lock:
                errors.append(e)

    rounds, per_round = 50, 3
    for _ in range(rounds):
        threads = [threading.Thread(target=call, args=(pick.uniform(0, 0.1),)) for _ in range(per_round)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(120)
        time.sleep(pick.choice([0.0, 0.04, 0.06, 0.2]))  # a stop falls between rounds, or not
    assert not errors, errors[:5]
    assert len(answers) == rounds * per_round, "a call stayed without answer"
    started = set(answers)
    assert len(started) > 1, "no child was ended at rest between the calls"
    current = _pids("tables")
    assert _ended(started - current), "a child ended at rest still runs"
    assert len(started & _children()) <= 1, "two children of the tables live at once"
    assert _at_rest("tables") and _ended(started)


# ---- point 8: a page analysed at the same revision starts no child ---------------------------

def test_a_page_already_analysed_is_served_without_starting_the_child(rest):
    _open(F33.table_pdf("lined"))
    first = selection.tables(0)
    assert len(rest) == 1
    assert _at_rest("tables")
    assert selection.tables(0) == first
    assert len(rest) == 1 and "tables" not in selection._pools, "the child was started again"


# ---- point 9: the protections of before stay -------------------------------------------------

def test_a_child_that_never_answers_is_ended_and_the_next_call_starts_another(rest, monkeypatch):
    monkeypatch.setattr(selection, "CHILD_TIMEOUT", 3)
    pid = selection._apart("tables", os.getpid)
    with pytest.raises(Late):
        selection._apart("tables", _slow_pid, 60)
    assert _ended({pid})
    other = selection._apart("tables", os.getpid)
    assert other != pid


def test_a_broken_child_is_replaced_once(rest):
    pid = selection._apart("tables", os.getpid)
    child = psutil.Process(pid)
    child.kill()
    child.wait(10)
    other = selection._apart("tables", os.getpid)
    assert other != pid and other in _children()
    if os.name == "nt":
        assert selection._stdin_quiet, "the standard input is not turned away before a start"
