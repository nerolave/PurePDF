"""Defect: a PDF whose page tree announces a false page count gets a bare HTTP 500.

`document.open_bytes` reads `doc.page_count` (app/engine/document.py, check of the page count)
outside the error translation; PyMuPDF raises `RuntimeError: Invalid number of pages`, which
escapes as `500 Internal Server Error` in plain text. The page then shows
"Erreur inattendue : HTTP 500" instead of the refusal of recipe point 7.

Expected: the file is refused with a JSON error code that the page translates (400 class),
and the current document stays open and intact.
"""

from __future__ import annotations

import httpx

from fixtures import e01_pdfs


def test_false_page_count_is_refused_with_a_code(server):
    client = httpx.Client(base_url=server.url, headers=server.headers(), timeout=20)
    good = e01_pdfs.multi_page_pdf()
    assert client.post("/api/document/open-file", files={"file": ("bon.pdf", good)}).status_code == 200
    before = client.get("/api/document").json()
    assert before["open"] and before["page_count"] == 3

    full = e01_pdfs.multi_page_pdf(["a"] * 20)
    assert b"/Count 20" in full
    forged = full.replace(b"/Count 20", b"/Count 2000000000")
    r = client.post("/api/document/open-file", files={"file": ("faux.pdf", forged)},
                    data={"discard": "true"})

    assert client.get("/api/document").json() == before, "the current document changed"
    assert r.status_code < 500, f"HTTP {r.status_code}: {r.text[:120]}"
    assert r.headers.get("content-type", "").startswith("application/json"), r.text[:120]
    assert r.json().get("error"), r.text[:120]
