"""Defect B29 of step 25 (04/B24): a right-to-left text is refused by a generic failure.

Replacing « Facture » by « שלום » or « مرحبا » (Base 14 or Arial) failed in the final
reading of ``textedit.replace``: ``operation_failed``, « the new text cannot be read
back ». The writers lay the letters left to right, unshaped, and MuPDF reads a
right-to-left run back in another order. The paragraph writer of step 07
(``richtext.insert`` and ``edit``) fails the same way.

Expected: a coded refusal that says why, before anything is written, in every tool that
writes a new text (« Corriger le texte », the correction of a scan word, the formatted
text), each with its French message in the script that calls the route; the document
untouched. A text without such letters is still written.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.engine import document, ocr, richtext, textedit
from app.engine.document import DocumentError
from fixtures import e04_pdfs

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ["שלום", "مرحبا", "Facture שלום"]


def _open(case: str) -> list:
    document.open_bytes(getattr(e04_pdfs, f"{case}_pdf")(), name=f"{case}.pdf")
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "Facture")
    return [(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]


def _state() -> tuple:
    info = document.info()
    with document.locked() as doc:
        # no_new_id: MuPDF renews the second /ID of the trailer at every write (B33)
        return info["revision"], info["modified"], doc.tobytes(no_new_id=True)


def _refused(call, code: str) -> None:
    before = _state()
    with pytest.raises(DocumentError) as err:
        call()
    assert err.value.code == code, (err.value.code, err.value.detail)
    assert _state() == before


@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("case", ["base14", "arial_full"])
def test_correction_refuses_right_to_left_with_its_code(case, text):
    pt = _open(case)
    _refused(lambda: textedit.replace(0, [pt], text, document.info()["revision"]),
             "textedit_right_to_left")


@pytest.mark.parametrize("text", TEXTS)
def test_scan_word_correction_refuses_right_to_left_with_its_code(text):
    pt = _open("base14")
    _refused(lambda: ocr.fix(0, pt, text, document.info()["revision"]), "ocr_right_to_left")


@pytest.mark.parametrize("text", TEXTS)
def test_formatted_text_refuses_right_to_left_with_its_code(text):
    _open("base14")
    _refused(lambda: richtext.insert(0, 72, 300, text, "win:arial.ttf", 11, "#000000"),
             "richtext_right_to_left")


def test_a_left_to_right_text_is_still_written():
    pt = _open("arial_full")
    textedit.replace(0, [pt], "Avoir", document.info()["revision"])
    with document.locked() as doc:
        assert "Avoir" in doc[0].get_text()


@pytest.mark.parametrize("script,code", [("textedit.js", "textedit_right_to_left"),
                                         ("ocr.js", "ocr_right_to_left"),
                                         ("richtext.js", "richtext_right_to_left")])
def test_each_script_says_why_in_french(script, code):
    source = (ROOT / "app" / "static" / script).read_text(encoding="utf-8")
    start = source.index("const MESSAGES = {")
    block = source[start:source.index("};", start)]
    line = next((ln for ln in block.splitlines() if ln.strip().startswith(code + ":")), None)
    assert line is not None, f"no message for {code} in {script}"
    assert "droite à gauche" in line
