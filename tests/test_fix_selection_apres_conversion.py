"""After « Rendre le texte modifiable » (step 35), « Sélectionner » (step 33) reads the converted text.

B03 of step 35, left to the pilot until both steps were merged: the selection of a converted scan
copies its words as true text, and no longer waits for an OCR reading of the page.
"""

from __future__ import annotations

import pytest

from app.engine import document, ocr, scanedit, selection
from fixtures import e05_pdfs, e35_pdfs


@pytest.fixture(autouse=True)
def languages(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    yield
    scanedit.wait(60)
    document.close()


def words_of(page_no: int = 0) -> list[str]:
    # A word is its placement numbers, then its text, then its line number (and 1 for a text of « Texte »).
    return [next(x for x in w if isinstance(x, str)) for w in selection.layer(page_no)["words"]]


def test_a_converted_letter_is_selected_and_copied_as_true_text():
    scan = e35_pdfs.letter(300)
    document.close()
    document.open_bytes(scan.data, name="lettre.pdf")
    assert selection.layer(0)["scan"] in ("pending", "read")  # a scan before the conversion
    job = scanedit.convert(scope="all")
    assert job["state"] == "done", job
    layer = selection.layer(0)
    assert layer["scan"] is None  # true text now: no OCR reading is waited for
    expected = " ".join(line for line in e35_pdfs.LETTER if line).split()
    got = words_of(0)
    found = sum(1 for w in expected if w in got)
    assert found >= 0.9 * len(expected), (found, len(expected), got[:30])
    text = selection.document_text()["text"]
    assert "Pierre Martin" in text
    assert selection.document_text()["pending"] == []
