"""Step 41, point 10: telling a kept page costs little. On a scan made of 20 A4 pages, already
read, after the rotation of one page, ``GET /api/selection/scans`` answers in less time than the
read of one page by the OCR, both measured in this test (a timed test, in a file of its own so
that it can be left out on a loaded machine)."""

from __future__ import annotations

import json
import time
import urllib.request

import pytest

from app.engine import document, ocr, pages, selection
from fixtures import e05_pdfs
from fixtures import e41_pdfs as F


def test_the_scans_to_read_answer_faster_than_one_page_of_ocr(monkeypatch, make_server):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/ (as the tests of step 05)")
    monkeypatch.setenv(ocr.ENV, str(folder))
    data = F.scan_pdf(20, dpi=200)
    document.open_bytes(data, name="scan20.pdf")
    durations = []
    for n in selection.scans()["pages"]:
        start = time.perf_counter()
        selection.read_scan(n)
        durations.append(time.perf_counter() - start)
    one_page = min(durations)
    pages.rotate([7], 90)
    server = make_server()
    request = urllib.request.Request(server.url + "/api/selection/scans", headers=server.headers())
    start = time.perf_counter()
    with urllib.request.urlopen(request) as reply:
        body = json.loads(reply.read())
    answer = time.perf_counter() - start
    assert body["pages"] == [7]
    assert answer < one_page, (answer, one_page)
