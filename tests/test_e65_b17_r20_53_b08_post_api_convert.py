"""Step 65, B17 (53/B08, point 20 of the recipe): ``POST /api/convert/pdf-to-word`` demands the
revision of the document.

The model ``ToWord`` of app/routes/pages.py had no ``revision``: a list of pages (0 based) was
applied to the document as it was at the conversion, whereas the other routes that change or read
pages by their numbers check the revision the page shows. Expected: a list of pages comes with the
revision it was read on, and a revision that is no longer the current one is refused
(``stale_revision``), nothing written; the page sends it. A conversion of the whole document names
no page and needs none.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from app.engine import document
from fixtures import e53_pdfs as g

ROOT = Path(__file__).resolve().parents[1]


def test_a_range_converted_to_word_carries_its_revision(make_server, tmp_path):
    server = make_server()
    document.open_bytes(g.long_pdf(3), name="trois.pdf")
    revision = document.info()["revision"]
    url = server.url + "/api/convert/pdf-to-word"

    def post(name, **body):
        return httpx.post(url, json={"path": str(tmp_path / name), **body}, headers=server.headers(), timeout=120)

    answers = {
        "without revision": post("a.docx", pages=[1]),
        "stale revision": post("b.docx", pages=[1], revision=revision - 1),
        "not an integer": post("c.docx", pages=[1], revision="1"),
    }
    seen = {name: (r.status_code, r.json().get("error")) for name, r in answers.items()}
    assert seen == {"without revision": (422, "bad_request"), "stale revision": (409, "stale_revision"),
                    "not an integer": (422, "bad_request")}, seen
    assert not list(tmp_path.glob("*.docx"))  # nothing written
    assert post("d.docx", pages=[1], revision=revision).status_code == 200
    assert post("e.docx").status_code == 200  # the whole document: no page named


def test_the_page_sends_the_revision_of_the_pages_chosen():
    script = (ROOT / "app" / "static" / "pages.js").read_text(encoding="utf-8")
    start = script.index("async function pdfToWordNow(")
    body = script[start:script.index("\n  }\n", start)]
    assert "body.revision" in body, body
