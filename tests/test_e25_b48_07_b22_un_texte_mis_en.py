"""Defect B48 of step 25 (07/B22): a formatted text past the page edge is refused generically.

``POST /api/richtext/insert`` of a long line that runs past the right edge, or of three
lines whose last ones fall under the bottom of the page, failed in ``_check_written``
(« the new text cannot be read back »: MuPDF reads no letter outside the page), and the
page showed « L'opération « Ajout de texte » a échoué ; le document est resté tel
qu'avant. », without the reason.

Expected: a refusal coded ``richtext_off_page`` whose French message (in the
``MESSAGES`` of ``richtext.js``) says the text would leave the page, the document
unchanged; a text that MuPDF still reads (a letter just over the edge) is written as
before.
"""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pymupdf
import pytest

from app.engine import document, richtext
from app.engine.document import DocumentError
from fixtures import e04_pdfs

ROOT = Path(__file__).resolve().parents[1]
_NO_ID = re.compile(rb"/ID\[<[0-9A-Fa-f]*><[0-9A-Fa-f]*>\]")
WIDTH = pymupdf.Font("helv").text_length("Bonjour", 11)

CASES = {
    "long line": (10, 10, "mot " * 60),
    "bottom": (10, 840, "x\ny\nz"),
    "right": (590, 10, "Bonjour"),
}


def _content() -> tuple:
    with document.locked() as doc:
        # the /ID of the trailer left out: the undo snapshot renews its second part (B33)
        return document.info()["modified"], _NO_ID.sub(b"", doc.tobytes(no_new_id=True))


@pytest.mark.parametrize("case", list(CASES))
def test_a_text_past_the_page_edge_is_refused_with_its_reason(case):
    x, y, text = CASES[case]
    document.open_bytes(e04_pdfs.base14_pdf(), name="base14.pdf")
    before = _content()
    with pytest.raises(DocumentError) as err:
        richtext.insert(0, x, y, text, "helv", 11, "#000000", bold=True)
    assert err.value.code == "richtext_off_page", (err.value.code, err.value.detail)
    assert _content() == before


def test_the_route_answers_the_code(make_server):
    document.open_bytes(e04_pdfs.base14_pdf(), name="base14.pdf")
    server = make_server()
    r = httpx.post(f"{server.url}/api/richtext/insert", headers=server.headers(), timeout=60,
                   json={"page": 0, "x": 10, "y": 840, "text": "x\ny\nz", "font": "helv", "size": 11,
                         "color": "#000000", "bold": True})
    assert r.status_code == 422 and r.json()["error"] == "richtext_off_page", r.text


def test_a_letter_just_over_the_edge_is_still_written():
    # the last letter ends 2.5 pt past the right edge: MuPDF still reads it
    document.open_bytes(e04_pdfs.base14_pdf(), name="base14.pdf")
    richtext.insert(0, 595 - WIDTH + 2.5, 10, "Bonjour", "helv", 11, "#000000")
    with document.locked() as doc:
        assert "Bonjour" in doc[0].get_text()


def test_the_page_says_why_in_french():
    source = (ROOT / "app" / "static" / "richtext.js").read_text(encoding="utf-8")
    start = source.index("const MESSAGES = {")
    block = source[start:source.index("};", start)]
    line = next((ln for ln in block.splitlines() if ln.strip().startswith("richtext_off_page:")), None)
    assert line is not None and "page" in line.split(":", 1)[1]
