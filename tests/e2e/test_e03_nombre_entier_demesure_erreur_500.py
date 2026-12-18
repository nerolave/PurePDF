"""Defect: an integer too large for a float (10**400) as a coordinate or a size gives a 500.

JSON carries integers of any length; ``_number`` of ``app/engine/overlay.py`` calls
``math.isfinite`` on it, which raises OverflowError ("int too large to convert to
float") instead of the coded refusal. Seen on /api/overlay/text (x, y, size) and
/api/overlay/image (rect). Expected (recipe 18, property 5): a coded error (4xx with
an ``error`` code the page translates), never a 500, and the document unchanged.
"""

from __future__ import annotations

import httpx
import pytest

from fixtures import e03_pdfs

BIG = 10 ** 400

TEXT = {"page": 0, "x": 50, "y": 50, "text": "X", "font": "helv", "size": 12, "color": "#000000"}
CASES = {
    "text-x": ("/api/overlay/text", {**TEXT, "x": BIG}),
    "text-y": ("/api/overlay/text", {**TEXT, "y": BIG}),
    "text-size": ("/api/overlay/text", {**TEXT, "size": BIG}),
    "image-rect": ("/api/overlay/image", {"page": 0, "rect": [10, 10, BIG, 60], "image": "x"}),
}


@pytest.mark.parametrize("case", list(CASES))
def test_integer_too_large_for_a_float_gets_a_coded_error(server, case):
    route, body = CASES[case]
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=30) as client:
        r = client.post("/api/document/open-file", data={"discard": "true"},
                        files={"file": ("a.pdf", e03_pdfs.pages_pdf(), "application/pdf")})
        assert r.status_code == 200, r.text
        before = client.get("/api/document").json()
        # Precondition, read apart: the same body with an ordinary number is a valid request
        # shape (the route answers with a coded error or a write, never a 500).
        assert before["open"] and before["page_count"] >= 1

        r = client.post(route, json=body)
        after = client.get("/api/document").json()

    assert r.status_code < 500, f"{case}: {r.status_code} {r.text[:200]}"
    assert 400 <= r.status_code < 500 and "error" in r.json(), r.text[:200]
    assert after["revision"] == before["revision"] and after["modified"] == before["modified"]
