"""Defect (security pass of tour 5, step 04): a letter whose glyph the replacement font
shares with a lower code point is read back as that other letter.

``fonts.install`` writes a ``ToUnicode`` that reads each glyph of Arial as its lowest
code point (not a format character), and ``FontPlan.read`` predicts that reading, so
``_draws`` and the final reading of ``replace`` accept it. In Arial, U+2215 (division
slash) shares the glyph of U+2044 (fraction slash): "1∕2" typed is written,
and the page and the saved file read another text, which is not its compatibility
equivalent either (``unicodedata.normalize("NFKC")``). A search for the typed text
does not find it. The original font (Arial whole, reused) reads it as typed: control
below.

Expected (property 7 of the pass, B20): the new text is read back as typed or as its
compatibility equivalent; otherwise the correction is refused without effect.
"""

from __future__ import annotations

import unicodedata

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs

TEXTS = ["1∕2"]
# The whole category (step 23): other letters whose Arial glyph is shared with a
# lower code point that is not their NFKC equivalent (U+2016, schwa U+04D8 and
# U+04D9, Persian digits U+06F0 U+06F1, U+A78F).
SHARED = TEXTS + ["a‖b", "Әә", "۰۱", "aꞏb"]


def _norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).split())


def _found(page_text: str, typed: str) -> bool:
    return _norm(typed) in _norm(page_text)


def _correct(case: str, text: str, tmp_path) -> tuple[str, str]:
    data = e04_pdfs.CASES[case][0]()
    with pymupdf.open("pdf", data) as src:
        r = pymupdf.Rect([w for w in src[0].get_text("words") if w[4] == "Facture"][0][:4])
    document.open_bytes(data, name=f"{case}.pdf", discard=True)
    try:
        res = textedit.replace(0, [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]], text,
                               document.info()["revision"])
    except document.DocumentError:
        return "refused", ""
    out = tmp_path / "out.pdf"
    document.save(str(out))
    with pymupdf.open(str(out)) as again:
        written = again[0].get_text()
    return res["font"], written


@pytest.mark.parametrize("text", TEXTS)
def test_control_the_original_arial_reads_the_typed_text(text, tmp_path):
    font, written = _correct("arial_full", text, tmp_path)
    assert font != "refused"
    assert _found(written, text), (font, written)


@pytest.mark.parametrize("text", SHARED)
@pytest.mark.parametrize("case", ["base14", "arial_subset"])
def test_a_typed_letter_is_never_read_back_as_another_one(case, text, tmp_path):
    font, written = _correct(case, text, tmp_path)
    if font == "refused":
        return  # a refusal without effect is conforming
    line = [l for l in written.splitlines() if l.strip() and l.strip()[0] in (text[0], "1")]
    assert _found(written, text), (
        f"{case}: typed {[f'U+{ord(c):04X}' for c in text]}, written in {font}, "
        f"line read back {[[f'U+{ord(c):04X}' for c in l] for l in line]}")
