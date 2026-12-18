"""B03: the bound of 500 characters of a new text, at the API.

The old test took a 200 for a refusal and was always true. Here the text is set
in 4 pt Helvetica, so that 500 narrow letters really fit up to the edge of the
page: 500 characters are accepted and read back; 501 are refused with the code
of the bound, ``textedit_text_too_long`` (``textedit_too_long`` is the other
refusal, a text that does not fit even at half size), with the exact status 422,
and the document is left as it was (same revision, same text of the page).
"""

from __future__ import annotations

import httpx
import pymupdf
import pytest

from app.engine import document

WORD = "petit"


def small_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((20, 100), WORD, fontsize=4, fontname="helv")  # alone: room to the page edge
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def replace(make_server):
    server = make_server()
    document.open_bytes(small_pdf(), name="petit.pdf")
    with document.locked() as doc:
        rect = pymupdf.Rect(next(w for w in doc[0].get_text("words") if w[4] == WORD)[:4])
    point = [(rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2]

    def call(text):
        body = {"page": 0, "points": [point], "text": text, "revision": document.info()["revision"]}
        return httpx.post(f"{server.url}/api/textedit/replace", json=body, headers=server.headers(),
                          timeout=30)

    return call


def page_text() -> str:
    with document.locked() as doc:
        return doc[0].get_text()


def test_501_characters_are_refused_with_the_code_of_the_bound(replace):
    before_rev, before_text = document.info()["revision"], page_text()
    r = replace("i" * 501)
    assert (r.status_code, r.json().get("error")) == (422, "textedit_text_too_long"), r.text
    assert document.info()["revision"] == before_rev
    assert not document.info()["modified"]
    assert page_text() == before_text


def test_500_characters_that_fit_are_accepted_and_read_back(replace):
    r = replace("i" * 500)
    assert r.status_code == 200, r.text
    assert r.json()["reduced"] is False
    words = page_text().split()
    assert "i" * 500 in words and WORD not in words
