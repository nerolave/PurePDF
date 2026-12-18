"""Step 55, security pass of turn 2: a search request refused for a page of departure past the end
still abandons a new search that has not yet read the page count of the current revision.

Defect (distinct from B02 of step 55, closed): since B02, ``recherche.find`` refuses ``start``
past the end before it takes a number only when a search has already read the page count of the
current revision (``_count``). A new search R1 started right after an opening or an edit, waiting
for the lock of the document (held by a page drawn, a computation), has not read it yet. A refused
request R2 sent meanwhile passes the check without the lock, takes a number (``_latest``), then
waits for the lock behind R1; R1 reads the count, gives the lock back, finds ``search != _latest``
before its first page and answers ``abandoned``; R2 is refused afterwards and gives the number
back, too late.

The test forces one order the real lock allows: R1 gets the lock first, R2 gets it once R1 went
past its first page (or ended). The lock is the real one; only the moment each thread asks it is
held back.

Expected (recette 55, point 8): a request refused for its page of departure leaves the search
running intact: R1 answers ``abandoned`` False.
"""

from __future__ import annotations

import contextlib
import threading
import time

import pytest

from app.engine import document, recherche
from app.engine.document import DocumentError
from fixtures import e49_pdfs as F
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


@pytest.fixture
def long_doc():
    document.open_bytes(F.long_doc(), "long.pdf")


def _wait(condition, limit=10.0):
    deadline = time.monotonic() + limit
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.01)
    return condition()


def test_a_refused_request_while_a_new_search_waits_for_the_lock_leaves_it_running(long_doc, monkeypatch):
    with document.locked() as doc:
        count = doc.page_count
    assert count > 1
    # precondition: no search has read the page count of this revision yet (a fresh opening)
    assert recherche._count[0] != document._s.revision

    real = document.locked
    threads: dict[str, threading.Thread] = {}
    r1_may_go = threading.Event()
    r1_past = threading.Event()      # R1 went past its first check (second call of the lock) or ended
    r2_waits = threading.Event()     # R2 asks the lock
    r1_calls = [0]

    @contextlib.contextmanager
    def gated():
        me = threading.current_thread()
        if me is threads.get("r1"):
            r1_calls[0] += 1
            if r1_calls[0] == 1:
                r1_may_go.wait(10)
            elif r1_calls[0] == 2:
                r1_past.set()
        elif me is threads.get("r2"):
            r2_waits.set()
            r1_past.wait(10)
        with real() as doc:
            yield doc

    monkeypatch.setattr(document, "locked", gated)
    results: dict = {}

    def r1():
        try:
            results["r1"] = recherche.find("aiguille")
        finally:
            r1_past.set()

    def r2():
        try:
            recherche.find("x", False, None, count + 1)
            results["r2"] = "accepted"
        except DocumentError as e:
            results["r2"] = e.code

    threads["r1"] = threading.Thread(target=r1)
    threads["r2"] = threading.Thread(target=r2)
    latest = recherche._latest
    threads["r1"].start()
    assert _wait(lambda: recherche._latest != latest)        # R1 took its number, waits for the lock
    threads["r2"].start()
    _wait(lambda: r2_waits.is_set() or not threads["r2"].is_alive(), 2.0)
    r1_may_go.set()
    threads["r1"].join(15)
    threads["r2"].join(15)
    assert not threads["r1"].is_alive() and not threads["r2"].is_alive()
    assert results.get("r2") == "no_such_page"              # precondition: R2 was refused
    assert results["r1"]["abandoned"] is False, (
        f"a request refused (start {count + 1} of {count} pages) abandoned the new search running")
