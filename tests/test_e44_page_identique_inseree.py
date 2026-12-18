"""Step 44, point 14 (B03 of step 41, reported): a scanned page identical to a page already read,
inserted from another PDF (``pages.insert``), follows the rule of the rank of step 41: it has the
image key of the page it repeats and the next rank, so only it is read, and the pages already
read are not read again.

The OCR is replaced by a function of the image only, counted (as tests/test_e41_lecture_gardee.py).
"""

from __future__ import annotations

import hashlib

import pymupdf
import pytest

from app.engine import document, ocr, pages, selection
from fixtures import e41_pdfs as F

SMALL = (300, 424)


def _fake_read(data: bytes, tessdata: str) -> dict:
    with pymupdf.open("pdf", data) as doc:
        pix = doc[0].get_pixmap(dpi=ocr.DPI, colorspace=pymupdf.csGRAY, alpha=False, annots=False)
    digest = hashlib.sha1(pix.samples).hexdigest()
    return {"words": [((20.0, 20.0, 120.0, 34.0), "w" + digest[:8])], "grids": []}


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
    yield calls
    document.close()


def _words(n: int) -> list[str]:
    return [w[5] for w in selection.layer(n)["words"]]


def test_an_identical_page_inserted_from_another_pdf_takes_the_next_rank(reads):
    first_lines = [t.format(n=1) for t in F.LINES[0]]
    document.close()
    document.open_bytes(F.scan_pdf(3, size=SMALL), name="scan.pdf")
    for n in selection.scans()["pages"]:
        selection.read_scan(n)
    assert len(reads) == 3
    before = [_words(n) for n in range(3)]
    # another PDF whose only page draws what page 0 draws
    other = F.scan_pdf(lines=[first_lines], size=SMALL)
    pages.insert([(other, "other.pdf")], None, 0)  # the copy comes as page 1
    with document.locked() as doc:
        keys = [selection._page_key(doc, n) for n in range(4)]
    assert keys[1][0] == keys[0][0], "the inserted page has not the image key of the page it repeats"
    assert keys[1][1] == 1, "the inserted page has not the next rank of its image"
    assert selection.scans()["pages"] == [1], "only the inserted page is to read"
    for n, old in ((0, 0), (2, 1), (3, 2)):
        assert selection.layer(n)["scan"] == "read" and _words(n) == before[old]
    assert len(reads) == 3, "a page already read was read again"
    selection.read_scan(1)
    assert len(reads) == 4 and _words(1) == before[0]
