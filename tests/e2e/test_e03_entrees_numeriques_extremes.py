"""Category of B18: no numeric input of the step 03 routes gives a 500, whatever its value.

Beyond the red test (10**400 in x, y, size, rect): huge negative integers, floats at the
edge of the double range, 1e400 (parsed to infinity) in every number read from the JSON
body (page, x, y, size, each corner of rect, xref, field value, image id), on
/api/overlay/text, /image and /field. Each gets a coded 4xx, the document unchanged.
"""

from __future__ import annotations

import json

import httpx
import pytest

from fixtures import e03_pdfs

# Raw JSON literals, sent as written: Python's json would refuse to emit some of them.
VALUES = ["1" + "0" * 400, "-1" + "0" * 400, "1e400", "-1e400", "1.7976931348623157e308",
          "-1.7976931348623157e308"]

TEXT = {"page": 0, "x": 50, "y": 50, "text": "X", "font": "helv", "size": 12, "color": "#000000"}
IMAGE = {"page": 0, "rect": [10, 10, 100, 60], "image": "x"}
FIELD = {"page": 0, "xref": 1, "value": "a", "doc_token": "t"}


def _cases():
    for key in ("page", "x", "y", "size"):
        yield "text", key, TEXT
    yield "image", "page", IMAGE
    for i in range(4):
        yield "image", f"rect{i}", IMAGE
    yield "image", "image", IMAGE
    for key in ("page", "xref", "value"):
        yield "field", key, FIELD


def _body(base: dict, key: str, literal: str) -> str:
    body = json.loads(json.dumps(base))
    marker = "__N__"
    if key.startswith("rect"):
        body["rect"][int(key[4:])] = marker
    else:
        body[key] = marker
    return json.dumps(body).replace(f'"{marker}"', literal)


CASES = [(route, key, base, v) for route, key, base in _cases() for v in VALUES]


@pytest.mark.parametrize("route,key,base,literal", CASES,
                         ids=[f"{r}-{k}-{v[:8]}" for r, k, _, v in CASES])
def test_extreme_number_in_any_numeric_input_gets_a_coded_error(server, route, key, base, literal):
    pdf = e03_pdfs.form_pdf() if route == "field" else e03_pdfs.pages_pdf()
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=30) as client:
        r = client.post("/api/document/open-file", data={"discard": "true"},
                        files={"file": ("a.pdf", pdf, "application/pdf")})
        assert r.status_code == 200, r.text
        before = client.get("/api/document").json()
        r = client.post(f"/api/overlay/{route}", content=_body(base, key, literal),
                        headers={"Content-Type": "application/json"})
        after = client.get("/api/document").json()

    assert 400 <= r.status_code < 500, f"{r.status_code} {r.text[:200]}"
    assert "error" in r.json(), r.text[:200]
    assert after["revision"] == before["revision"] and after["modified"] == before["modified"]
