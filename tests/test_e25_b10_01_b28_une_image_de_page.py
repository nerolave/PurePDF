"""Step 25, B10 (01/B28): a page image asked with the revision of a previous document is
served with the content of the current one.

Defect: ``GET /api/document/page/{n}.png`` ignored ``rev``: the address of an image of A,
asked once B is open, was answered with the page of B, so one address gave two renditions.

Expected: an image address renders only the state it names; a ``rev`` that is not the
current revision (a previous document, or a state since changed) is refused (409
``stale_revision``), the current one is served, and an address without ``rev`` is served as
before.
"""

from __future__ import annotations

import httpx
import pytest

from app.engine import document, pages
from app.engine.document import DocumentError
from fixtures import e25_m3_pdfs as f


@pytest.fixture
def get(make_server):
    server = make_server()

    def call(query):
        return httpx.get(f"{server.url}/api/document/page/0.png?{query}&token={server.token}",
                         timeout=30)

    return call


def test_the_revision_of_a_previous_document_is_refused(get):
    a = document.open_bytes(f.words_pdf(["aaaa"]), name="a.pdf")["revision"]
    first = get(f"zoom=1&rev={a}")
    assert first.status_code == 200
    b = document.open_bytes(f.words_pdf(["bbbb"]), name="b.pdf")["revision"]
    stale = get(f"zoom=1&rev={a}")
    assert stale.status_code == 409, stale.status_code
    assert stale.json()["error"] == "stale_revision"
    current = get(f"zoom=1&rev={b}")
    assert current.status_code == 200 and current.content != first.content


def test_a_state_since_changed_is_refused(get):
    before = document.open_bytes(f.words_pdf(), name="a.pdf")["revision"]
    after = pages.rotate([0], 90)["revision"]
    assert get(f"zoom=1&rev={before}").status_code == 409
    assert get(f"zoom=1&rev={after}").status_code == 200


def test_without_rev_it_is_served_as_before(get):
    document.open_bytes(f.words_pdf(), name="a.pdf")
    assert get("zoom=1").status_code == 200


def test_the_engine_refuses_it_too():
    a = document.open_bytes(f.words_pdf(), name="a.pdf")["revision"]
    document.open_bytes(f.words_pdf(["autre"]), name="b.pdf")
    with pytest.raises(DocumentError) as err:
        document.render_png(0, 1.0, revision=a)
    assert err.value.code == "stale_revision" and err.value.status == 409
