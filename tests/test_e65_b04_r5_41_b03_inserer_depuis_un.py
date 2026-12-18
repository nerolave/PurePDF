"""Step 65, point 5 (41 B03): inserting from another PDF a scanned page already read does not read it again.

Before the fix, a read was kept by (image key, rank), the rank counting the pages before it of the
same image: the copy of page 2 inserted after page 0 took rank 0 and the read of the original,
which became rank 1, so the original was given to the OCR again although its image was read
(scenario G of the probe of step 41, reproduced by the arbiter in ``sonde41_G.py``). Expected: a
read of the same image, kept under another rank, serves without the OCR, and both pages give the
words of that read.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, ocr, pages, selection
from fixtures import e41_pdfs as F
from test_e41_lecture_gardee import _fake_read

SMALL = (300, 424)


@pytest.fixture
def reads(monkeypatch):
    calls: list[str] = []

    def counted(data: bytes, tessdata: str) -> dict:
        got = _fake_read(data, tessdata)
        calls.append(got["words"][0][1])
        return got

    monkeypatch.setattr(selection, "_read_apart", counted)
    monkeypatch.setattr(ocr, "status", lambda: {"available": True, "folder": "fake", "missing": [],
                                                "variable": None})
    return calls


def _words(n: int) -> list[str]:
    return [w[5] for w in selection.layer(n)["words"]]


def test_a_copy_of_a_page_read_inserted_from_another_pdf_is_not_read_again(reads):
    data = F.scan_pdf(6, size=SMALL)
    document.close()
    document.open_bytes(data, name="scan.pdf")
    for n in selection.scans()["pages"]:
        selection.read_scan(n)
    assert selection.scans()["pages"] == [] and len(reads) == 6
    words_of_2 = _words(2)
    with pymupdf.open("pdf", data) as one:
        one.select([2])
        copy = one.tobytes()
    pages.insert([(copy, "c.pdf")], None, 0)
    assert selection.scans()["pages"] == [], "a page whose image was read is to read again"
    assert len(reads) == 6
    # the copy, now page 1, and the original, now page 3, give the words of the read of page 2
    assert _words(1) == words_of_2 and _words(3) == words_of_2
    assert len(reads) == 6
