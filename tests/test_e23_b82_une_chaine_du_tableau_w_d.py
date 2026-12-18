"""Step 23, security pass of round 7: a /W array holding a PDF string whose digits look like an
indirect reference of more than 4 300 digits makes "Corriger le texte" answer 500.

Defect: the fix of B80 (commit f940a55) reads the indirect references of a /W array. Its
tokenizer ``_W_TOKEN`` takes ``\\d+\\s+\\d+\\s+R`` as one token wherever it stands, inside a
string too, and ``target`` calls ``int(ref.group(1))`` before its ``try``. A forged PDF whose
Type 0 (``Identity-H``) font has, after its sound widths, the entry ``60000 [( 111...1 0 R)]``
(5 000 digits, a string where a width stands) makes ``int`` raise ``ValueError: Exceeds the
limit (4300 digits) for integer string conversion`` out of ``fonts.choose``.
``textedit.replace`` calls it under the lock but outside ``document.apply``, and no handler of
the server maps a ValueError: ``POST /api/textedit/replace`` answers 500 Internal Server Error
and the page gets no message. Before round 7 (6310e26) the same array was out of the grammar:
the font was not reused and the word was corrected in the replacement font, as it still is
with a string of 4 000 digits (the control below).

Expected: as for every /W out of the PDF grammar (B70, B76), the font is not reused and the
word is corrected with the replacement font, or refused by a coded message; never a 500.
"""

from __future__ import annotations

import json
import sys

import httpx
import pymupdf
import pytest

from app.engine import document
from fixtures import e04_pdfs

WORD, NEW = "Facture", "Factures"
LIMIT = sys.get_int_max_str_digits() or 4300  # Python's limit of int(str); 4300 by default


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


@pytest.fixture
def api(make_server):
    server = make_server()

    def post(path, body):
        return httpx.post(f"{server.url}{path}", content=json.dumps(body),
                          headers={**server.headers(), "Content-Type": "application/json"}, timeout=60)

    return post


def _descendant(doc: pymupdf.Document) -> int:
    type0 = [f for f in doc[0].get_fonts(full=True) if f[2] == "Type0" and f[5] == "Identity-H"]
    if len(type0) != 1:
        raise Precondition(f"fonts of the page: {doc[0].get_fonts(full=True)}")
    return int(doc.xref_get_key(type0[0][0], "DescendantFonts")[1].strip("[] ").split()[0])


def _forged(digits: int) -> bytes:
    """The sound Type 0 font of the fixture, its /W followed by ``60000 [( 1...1 0 R)]``."""
    doc = pymupdf.open("pdf", e04_pdfs.cff_full_pdf())
    desc = _descendant(doc)
    kind, w = doc.xref_get_key(desc, "W")
    if kind == "xref":
        w = doc.xref_object(int(w.split()[0]), compressed=True)
    w = w.strip()
    doc.xref_set_key(desc, "W", w[:-1] + f" 60000 [( {'1' * digits} 0 R)]]")
    return doc.tobytes()


def _correct(api, tmp_path, digits: int):
    path = tmp_path / f"type0-w-chaine-{digits}.pdf"
    path.write_bytes(_forged(digits))
    # precondition, read apart: the string is stored in /W and the page still shows the word
    with pymupdf.open(str(path)) as check:
        stored = check.xref_get_key(_descendant(check), "W")[1]
        words = [w for w in check[0].get_text("words") if w[4] == WORD]
    if f"( {'1' * digits} 0 R)" not in stored or len(words) != 1:
        raise Precondition(f"forged /W stored: {stored[-80:]!r}, {len(words)} words {WORD}")
    r = pymupdf.Rect(words[0][:4])
    document.open_path(str(path), discard=True)
    return api("/api/textedit/replace", {"page": 0, "points": [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]],
                                         "text": NEW, "revision": document.info()["revision"]})


def test_control_a_string_of_4000_digits_in_w_is_corrected(api, tmp_path):
    """Control, not a defect: the same /W with a shorter digit run; the word is corrected."""
    reply = _correct(api, tmp_path, LIMIT - 300)
    assert reply.status_code == 200, f"{reply.status_code} {reply.text[:200]}"


def test_a_string_of_5000_digits_in_w_does_not_answer_500_to_richtext(api, tmp_path):
    """Same /W through "Modifier le paragraphe": ``richtext.write`` calls ``fonts.choose`` for
    each passage before ``document.apply``, as ``textedit.replace`` does."""
    path = tmp_path / "type0-w-chaine-richtext.pdf"
    path.write_bytes(_forged(LIMIT + 700))
    document.open_path(str(path), discard=True)
    blocks = api("/api/richtext/analyze", {"page": 0}).json()["blocks"]
    found = [b for b in blocks if WORD in b["text"]]
    if len(found) != 1:
        raise Precondition(f"blocks holding {WORD}: {[b['text'] for b in blocks]}")
    block = found[0]
    s = block["spans"][0]
    passage = {"text": block["text"].replace(WORD, NEW), "font": s["font_id"], "size": s["size"],
               "bold": s["bold"], "italic": s["italic"], "underline": False, "color": s["color"]}
    reply = api("/api/richtext/write", {"page": 0, "lines": [ln["rect"] for ln in block["lines"]],
                                        "mode": "paragraphe", "revision": document.info()["revision"],
                                        "passages": [passage]})
    assert reply.status_code != 500, f"POST /api/richtext/write answered 500: {reply.text[:200]}"
    assert reply.status_code == 200 or reply.json().get("error"), f"{reply.status_code} {reply.text[:200]}"


def test_a_string_of_5000_digits_in_w_does_not_answer_500(api, tmp_path):
    reply = _correct(api, tmp_path, LIMIT + 700)
    assert reply.status_code != 500, f"POST /api/textedit/replace answered 500: {reply.text[:200]}"
    assert reply.status_code == 200 or reply.json().get("error"), f"{reply.status_code} {reply.text[:200]}"
