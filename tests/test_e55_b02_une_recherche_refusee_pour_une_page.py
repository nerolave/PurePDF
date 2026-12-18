"""Step 55, defect B02: a search request refused for a page of departure past the end, or for a
stale revision, still abandoned a search running at the same moment.

Defect: ``recherche.find`` took the number of a new search (``_latest``) before it waited for
the lock of the document, and refused ``start`` past the last page or a stale revision only once
it held the lock; while it waited, the search running read ``search != _latest`` between two
pages and answered ``abandoned``. Only ``start < 0`` was refused in time.

Expected: a request refused for what it carries never touches ``_latest``, even while the lock
is held by the search running; that search goes on (``abandoned`` False). A valid new search
still stops it (``test_a_running_search_stops_when_a_new_one_starts`` of step 49).
"""

from __future__ import annotations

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


@pytest.mark.parametrize("kind", ["start_past_the_end", "stale_revision"])
def test_a_refused_request_while_a_search_runs_leaves_it_running(long_doc, monkeypatch, kind):
    first = recherche.find("aiguille")
    assert first["next"] is not None              # precondition: the search goes on in slices
    rev = first["revision"]
    if kind == "start_past_the_end":
        args, code = (False, rev, first["page_count"] + 1), "no_such_page"
    else:
        args, code = (False, rev + 1, 0), "stale_revision"
    errors: list = []

    def refused():
        try:
            recherche.find("x", *args)
        except DocumentError as e:
            errors.append(e.code)

    other = threading.Thread(target=refused)
    monkeypatch.setattr(recherche, "BUDGET", 600)
    real = recherche._page_text
    seen = []

    def slow(doc, n):
        seen.append(n)
        if len(seen) == 2:                        # the search running holds the lock here
            latest = recherche._latest
            other.start()
            deadline = time.monotonic() + 10      # generous: not a bound on the speed
            while other.is_alive() and recherche._latest == latest and time.monotonic() < deadline:
                time.sleep(0.01)
        return real(doc, n)

    monkeypatch.setattr(recherche, "_page_text", slow)
    r = recherche.find("aiguille", False, rev, first["next"], first["search"])
    other.join(10)
    assert not other.is_alive()
    assert errors == [code]                       # precondition: the request was refused
    assert r["abandoned"] is False, f"a request refused ({code}) abandoned the search running"
    assert r["next"] is None                      # it read every page left
