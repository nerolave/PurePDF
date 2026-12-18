"""Step 55, point 8 (defect B06 of step 49): a search request refused for its page of departure
abandoned the search running anyway.

Defect: ``recherche.find`` took the number of a new search, which abandons the one before, before
it checked ``start``; a request ``start=-1`` or ``start`` past the last page answered 404
``no_such_page`` and the search running then answered ``abandoned`` at its next slice.

Expected: a refused request changes nothing in the state of the server; the search running goes
on (``abandoned`` False, the same hits as a search never interrupted).
"""

from __future__ import annotations

import pytest

from app.engine import document, recherche
from app.engine.document import DocumentError
from fixtures import e49_pdfs as F
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


@pytest.fixture
def long_doc():
    document.open_bytes(F.long_doc(), "long.pdf")


@pytest.mark.parametrize("start", [-1, 301, 10**6])
def test_a_request_refused_for_its_start_leaves_the_running_search_intact(long_doc, start):
    first = recherche.find("aiguille")
    assert first["next"] is not None          # precondition: the search goes on in slices
    latest = recherche._latest
    with pytest.raises(DocumentError) as e:
        recherche.find("x", False, None, start)
    assert e.value.code == "no_such_page"     # precondition: the request is refused
    assert recherche._latest == latest
    goes_on = recherche.find("aiguille", False, first["revision"], first["next"], first["search"])
    assert goes_on["abandoned"] is False, "a refused request abandoned the search running"


def test_a_request_refused_for_a_stale_revision_leaves_the_running_search_intact(long_doc):
    first = recherche.find("aiguille")
    assert first["next"] is not None
    with pytest.raises(DocumentError) as e:
        recherche.find("x", False, first["revision"] + 1, 0)
    assert e.value.code == "stale_revision"
    goes_on = recherche.find("aiguille", False, first["revision"], first["next"], first["search"])
    assert goes_on["abandoned"] is False, "a refused request abandoned the search running"
