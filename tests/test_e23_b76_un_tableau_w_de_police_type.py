"""Step 23, security pass of round 5: a /W array of a Type 0 font with one bracket too many
makes "Corriger le texte" answer 500 Internal Server Error.

Defect: the fix of B70 (round 5) makes ``fonts._parse_widths`` refuse a malformed number of a
``/W`` array (None, the font then not reused) so that nothing raises out of ``fonts.choose``;
but it lets the brackets through unchecked, and the walk of the array still calls
``int(float(token))`` or ``float(token)`` on a bracket. A forged PDF whose Type 0
(``Identity-H``) font has ``/W [[500]]`` (or ``[1 2 [3]]``, ``[1 [500 [600]]]``) still draws
its text, but ``textedit.replace`` (``POST /api/textedit/replace``) raises
``ValueError: could not convert string to float: '['`` out of ``fonts.choose``: no handler of
the server maps it, so the page gets a 500 and no message.

Expected: as for a malformed number of /W (B70), the font is not reused and the correction is
written with a replacement font, or refused with a message; never an exception out of the
engine.
"""

from __future__ import annotations

import re
import time

import pymupdf
import pytest

from app.engine import document, fonts, textedit
from app.engine.document import DocumentError
from fixtures import e04_pdfs

WORD, NEW = "Facture", "Factures"


def _tokens(text: str) -> list:
    """The brackets and words of an array as MuPDF stores it (``[1 2[3]]`` for ``[1 2 [3]]``)."""
    return re.findall(r"\[|\]|[^\s\[\]]+", text)


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged(array: str) -> bytes:
    doc = pymupdf.open("pdf", e04_pdfs.cff_full_pdf())
    page = doc[0]
    type0 = [f for f in page.get_fonts(full=True) if f[2] == "Type0" and f[5] == "Identity-H"]
    if len(type0) != 1:
        raise Precondition(f"fonts of the page: {page.get_fonts(full=True)}")
    kind, value = doc.xref_get_key(type0[0][0], "DescendantFonts")
    desc = int(value.strip("[] ").split()[0])
    doc.xref_set_key(desc, "W", array)
    return doc.tobytes()


@pytest.mark.parametrize("array", ["[[500]]", "[1 2 [3]]", "[1 [500 [600]]]"])
def test_a_bracket_too_many_in_w_does_not_raise_out_of_the_correction(tmp_path, array):
    path = tmp_path / "type0-w-imbrique.pdf"
    path.write_bytes(_forged(array))
    # precondition, read apart: the forged /W is in the file and the page still shows the word
    check = pymupdf.open(str(path))
    words = [w for w in check[0].get_text("words") if w[4] == WORD]
    descs = [x for x in range(1, check.xref_length())
             if _tokens(check.xref_get_key(x, "W")[1]) == _tokens(array)]
    check.close()
    if len(words) != 1 or len(descs) != 1:
        raise Precondition(f"{len(words)} words {WORD}, {len(descs)} descendant fonts with /W {array}")
    r = pymupdf.Rect(words[0][:4])
    document.open_path(str(path), discard=True)
    try:
        textedit.replace(0, [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]], NEW, document.info()["revision"])
    except DocumentError:
        pass  # a refusal with a message is a conforming answer
    except Exception as exc:  # noqa: BLE001 - any other exception is the 500 of the route
        raise AssertionError(f"textedit.replace raised {type(exc).__name__}: {exc} on /W {array}") from exc


def test_control_the_sound_type0_font_is_reused():
    """Control, not a defect: the untouched /W of the same font is read and the font reused."""
    doc = pymupdf.open("pdf", e04_pdfs.cff_full_pdf())
    page = doc[0]
    span = next(s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]
                if WORD in s["text"])
    assert fonts.choose(page, NEW, span).kind == "resource"


# Every form of /W out of the PDF grammar (round 6 closes the family of B70 and B76): the font
# is not reused, nothing raises out of fonts.choose, and the reading is linear in /W.
TRIPLETS = "[" + " ".join(f"{c} 65535 500" for c in range(1000)) + "]"  # about 65 million codes in all
OUT_OF_GRAMMAR = {
    "nested": "[[500]]",
    "nested in a range": "[1 2 [3]]",
    "nested twice": "[1 [500 [600]]]",
    "not a number": "[1 [500 true]]",
    "a code left alone": "[1 2 500 4]",
    "range backwards": "[5 3 500]",
    "range of 65 537 codes": "[0 65536 500]",
    "more than 65 536 widths": "[0 40000 500 40001 80000 500]",
    "negative code": "[-1 2 500]",
    "code not whole": "[1.5 2 500]",
    "1000 triplets c 65535 w": TRIPLETS,
}


def _span(page) -> dict:
    return next(s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]
                if WORD in s["text"])


@pytest.mark.parametrize("array", list(OUT_OF_GRAMMAR.values()), ids=list(OUT_OF_GRAMMAR))
def test_w_out_of_the_grammar_is_not_reused(array):
    doc = pymupdf.open("pdf", _forged(array))
    stored = [x for x in range(1, doc.xref_length()) if _tokens(doc.xref_get_key(x, "W")[1]) == _tokens(array)]
    if len(stored) != 1:
        raise Precondition(f"{len(stored)} descendant fonts with the forged /W")
    page = doc[0]
    span = _span(page)
    t0 = time.perf_counter()
    plan = fonts.choose(page, NEW, span)
    elapsed = time.perf_counter() - t0
    assert plan.kind != "resource", f"the font with /W {array[:60]} is reused"
    assert elapsed < 1.0, f"fonts.choose took {elapsed:.2f} s on /W {array[:60]}"


@pytest.mark.parametrize("array", ["[1 [500", "[1 [500] 2", "[1 2 3]]", "[1 2", "1 2 500", "[1 [500 600]"])
def test_unclosed_or_unopened_brackets_read_as_no_widths(array):
    """MuPDF refuses these arrays in a forged file (it repairs them on opening): the reading of
    the text MuPDF hands back is tested directly."""
    assert fonts._parse_widths(array) is None


def test_control_sound_w_forms_are_read():
    """Control, not a defect: both forms of the grammar, mixed, and a full range of codes."""
    assert fonts._parse_widths("[1[500 600]2 3 700]") == {1: 0.5, 2: 0.7, 3: 0.7}
    assert len(fonts._parse_widths("[0 65535 500]")) == 65536
    assert fonts._parse_widths(None) == {} and fonts._parse_widths("[]") == {}
