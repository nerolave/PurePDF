"""Defect B06 of step 45: two words highlighted in one colour, with a space between them that is not
highlighted, got one fill that covered the space too (point 5: nothing under the neighbouring letters;
point 4: the field, which shows the space without fill, and the PDF disagreed).

Expected: a fill covers highlighted letters only, a space included only when it is highlighted itself:
two fills there, one fill when the space is highlighted with the words. Proved for « Modifier le
paragraphe » (where it was seen) and for a case of « Texte », which share the writer.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext, textlayer
from fixtures import e07_pdfs, e45_pdfs

PINK = "#f8bbd0"


def _pinks() -> list:
    want = tuple(int(PINK[i:i + 2], 16) / 255 for i in (1, 3, 5))
    with document.locked() as doc:
        return [pymupdf.Rect(d["rect"]) for d in doc[0].get_drawings()
                if d.get("fill") and all(abs(a - b) < 0.01 for a, b in zip(d["fill"], want))]


def _words(*names) -> list:
    """The rectangle of the first occurrence of each word on page 0."""
    with document.locked() as doc:
        words = doc[0].get_text("words")
    return [next(pymupdf.Rect(w[:4]) for w in words if w[4] == n) for n in names]


def _write(where: str, space_highlighted: bool) -> None:
    gap = {"highlight": PINK} if space_highlighted else {}
    if where == "paragraphe":
        document.close()
        document.open_bytes(e07_pdfs.CASES["rapport"]["build"](), name="b06.pdf")
        blk = next(b for b in richtext.analyze(0)["blocks"] if b["type"] == "paragraphe")
        s = blk["spans"][0]
        p = {"font": s["font_id"], "size": s["size"], "bold": False, "italic": False, "underline": False,
             "color": s["color"]}
        passages = [{**p, "text": "Cette", "highlight": PINK}, {**p, "text": " ", **gap},
                    {**p, "text": "année", "highlight": PINK}, {**p, "text": " reste simple."}]
        richtext.edit(0, [ln["rect"] for ln in blk["lines"]], passages, revision=document.info()["revision"],
                      mode="paragraphe")
    else:
        document.close()
        document.open_bytes(e45_pdfs.blank_pdf(), name="b06.pdf")
        p = {"font": "helv", "size": 20, "color": "#000000", "bold": False, "italic": False, "underline": False}
        runs = [{**p, "text": "Cette", "highlight": PINK}, {**p, "text": " ", **gap},
                {**p, "text": "année", "highlight": PINK}, {**p, "text": " reste simple."}]
        top = {k: runs[0].get(k) for k in ("font", "size", "color", "bold", "italic", "underline", "strike",
                                            "highlight")}
        textlayer.add({"page": 0, "x": 72, "y": 100, "text": "".join(r["text"] for r in runs), **top, "runs": runs})


@pytest.mark.parametrize("where", ["paragraphe", "texte"])
def test_a_space_not_highlighted_between_two_highlighted_words_gets_no_fill(where):
    _write(where, space_highlighted=False)
    fills = _pinks()
    cette, annee = _words("Cette", "année")
    assert len(fills) == 2, fills
    # each fill ends at its word: the space between them, from the end of « Cette » to the start of
    # « année », lies under none
    first, second = sorted(fills, key=lambda r: r.x0)
    assert first.x1 <= cette.x1 + 0.5 and second.x0 >= annee.x0 - 0.5, (fills, cette, annee)
    assert first.contains((cette.tl + cette.br) / 2) and second.contains((annee.tl + annee.br) / 2)


@pytest.mark.parametrize("where", ["paragraphe", "texte"])
def test_a_space_highlighted_with_the_words_shares_their_fill(where):
    _write(where, space_highlighted=True)
    fills = _pinks()
    cette, annee = _words("Cette", "année")
    assert len(fills) == 1, fills
    assert fills[0].x0 <= cette.x0 + 0.5 and fills[0].x1 >= annee.x1 - 0.5, (fills, cette, annee)
