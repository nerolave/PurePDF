"""Step 25, B19 (02/B23): a ``revision`` of a wrong type is taken for an absent one.

Defect: ``POST /api/convert/images-to-pdf`` replaced any ``revision`` that is not an integer
(``"5"``, ``5.0``, ``true``, ``[]``, ``{}``) by the state at the arrival of the request, so
``discard: true`` with such a value dropped the modified document without any question.

Expected: a ``revision`` of a wrong type is refused in 4xx and the document stays as it is;
an integer, ``null`` (what the page sends with no document) or no ``revision`` keep their
meaning.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.engine import convert, document, pages
from fixtures import e02_pdfs as e02
from fixtures import e25_m3_pdfs as f


@pytest.fixture
def post(make_server, monkeypatch):
    monkeypatch.setattr(convert, "_asked", None)  # a fresh server: no refusal asked yet
    server = make_server()

    def call(options):
        return httpx.post(server.url + "/api/convert/images-to-pdf", headers=server.headers(),
                          files=[("files", ("p.png", e02.png_image(), "image/png"))],
                          data={"options": json.dumps(options)}, timeout=60)

    return call


def _modified():
    document.open_bytes(f.words_pdf(), name="x.pdf")
    pages.rotate([0], 90)
    assert document.is_modified()
    return document.info()["revision"]


@pytest.mark.parametrize("revision", ["5", 5.0, True, False, [], {}, [1], {"a": 1}])
def test_a_revision_of_a_wrong_type_is_refused_and_drops_nothing(post, revision):
    before = _modified()
    reply = post({"discard": True, "revision": revision})
    assert 400 <= reply.status_code < 500, (reply.status_code, reply.text)
    info = document.info()
    assert info["name"] == "x.pdf" and info["modified"] and info["revision"] == before


def test_the_revision_of_the_page_still_drops_the_document_agreed(post):
    revision = _modified()
    reply = post({"discard": True, "revision": revision})
    assert reply.status_code == 200, reply.text
    assert document.info()["name"] == "p.pdf"


def test_null_without_a_document_still_opens(post):
    reply = post({"discard": False, "revision": None})
    assert reply.status_code == 200, reply.text
    assert document.info()["name"] == "p.pdf"
