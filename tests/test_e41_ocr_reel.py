"""Step 41, by the real OCR (Tesseract fra+eng in its child process): a rotation of one page reads
that page alone again, a word corrected on a scan (``ocr.fix``) reads its page alone again, and the
other pages keep their words. Skipped when the languages are missing, as tests/test_e33_selection.py.
"""

from __future__ import annotations

import pytest

from app.engine import document, ocr, pages, selection
from fixtures import e05_pdfs
from fixtures import e41_pdfs as F


def _lines(n: int) -> list[str]:
    lines: dict[int, list[str]] = {}
    for w in selection.layer(n)["words"]:
        lines.setdefault(w[6], []).append(w[5])
    return [" ".join(words) for _, words in sorted(lines.items())]


def test_by_the_real_ocr_one_operation_reads_one_page_again(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/ (as the tests of step 05)")
    monkeypatch.setenv(ocr.ENV, str(folder))
    calls = []
    real = selection._read_apart

    def counted(data, tessdata):
        calls.append(1)
        return real(data, tessdata)

    monkeypatch.setattr(selection, "_read_apart", counted)
    document.open_bytes(F.scan_pdf(3, dpi=200, table=False), name="scan.pdf")
    for n in selection.scans()["pages"]:
        selection.read_scan(n)
    assert len(calls) == 3
    before = [_lines(n) for n in range(3)]
    assert "Facture numéro 1 du client" in before[0]
    assert "Relevé 2 des comptes" in before[1]

    pages.rotate([2], 90)
    assert selection.scans()["pages"] == [2]
    selection.read_scan(2)
    assert len(calls) == 4
    assert [_lines(0), _lines(1)] == before[:2]

    # ocr.fix corrects a word the OCR of step 05 wrote in the document: that page has a text of
    # its own, so the selection reads it from the document, never from a kept read
    ocr.recognise([0])
    word = next(w for w in selection.layer(0)["words"] if w[5] == "client")
    x, y, width, height = word[:4]
    ocr.fix(0, [x + width / 2, y + height / 2], "patient", document.info()["revision"])
    assert selection.scans()["pages"] == []
    words = [w[5] for w in selection.layer(0)["words"]]
    assert "patient" in words and "client" not in words
    assert _lines(1) == before[1]
    document.undo()
    document.undo()  # the scan as it was read: its read is there, no OCR
    assert selection.scans()["pages"] == []
    assert _lines(0) == before[0]
    assert len(calls) == 4
