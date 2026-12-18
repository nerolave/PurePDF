"""Defect B28 of step 25 (04/B13): an integer coordinate of 400 digits answers a 500.

JSON integers have no bound: ``float()`` of one past 1e308 raises ``OverflowError``,
which ``textedit._number`` did not catch, so ``/api/textedit/locate`` and
``/api/textedit/replace`` answered 500 without a code (``overlay.py`` and
``richtext.py`` already caught it).

Expected (property 4 of step 04): a 4xx refusal coded ``textedit_bad_request``, as for
NaN and 1e400, on every route of « Corriger le texte » that reads a point (those of the
scan word of step 05 go through the same check and answer ``ocr_bad_request``), and the
document unchanged.
"""

from __future__ import annotations

import httpx
import pytest

from app.engine import document
from fixtures import e04_pdfs

HUGE = "1" + "0" * 400

# (route, raw body, expected code); {x} and {y} take a coordinate
ROUTES = [
    ("/api/textedit/locate", '{{"page": 0, "points": [[{x}, {y}]]}}', "textedit_bad_request"),
    ("/api/textedit/replace", '{{"page": 0, "points": [[{x}, {y}]], "text": "Avoir", "revision": {rev}}}',
     "textedit_bad_request"),
    ("/api/ocr/scan-word", '{{"page": 0, "points": [[{x}, {y}]]}}', None),
    ("/api/ocr/locate", '{{"page": 0, "point": [{x}, {y}]}}', "ocr_bad_request"),
    ("/api/ocr/fix", '{{"page": 0, "point": [{x}, {y}], "text": "Avoir", "revision": {rev}}}',
     "ocr_bad_request"),
]


@pytest.mark.parametrize("value", [HUGE, "-" + HUGE], ids=["huge", "minus_huge"])
@pytest.mark.parametrize("axis", ["x", "y"])
@pytest.mark.parametrize("route,body,code", ROUTES, ids=[r[0] for r in ROUTES])
def test_an_integer_coordinate_past_float_is_refused_with_a_code(make_server, route, body, code,
                                                                axis, value):
    document.open_bytes(e04_pdfs.base14_pdf(), name="base14.pdf")
    server = make_server()
    before = document.info()
    coords = {"x": "100", "y": "95", axis: value}
    raw = body.format(rev=before["revision"], **coords).encode("ascii")
    r = httpx.post(f"{server.url}{route}", content=raw, timeout=30,
                   headers={**server.headers(), "Content-Type": "application/json"})
    if code is None:
        # the scan word check answers "not a scan word" to any refused selection
        assert r.status_code == 200 and r.json()["scan"] is False, (r.status_code, r.text)
    else:
        assert 400 <= r.status_code < 500, (r.status_code, r.text)
        assert r.json()["error"] == code, r.text
    after = document.info()
    assert (after["revision"], after["modified"]) == (before["revision"], before["modified"])
