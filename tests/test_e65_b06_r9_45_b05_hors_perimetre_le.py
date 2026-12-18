"""Step 65, point 9 (45 B05): the line of a strike stays continuous over the space between two passages.

Before the fix, ``richtext._strikes`` drew one line per passage, from its first letter to its last:
« un mot important » all struck, « important » then made bold, gave two lines with a hole over the
space between « mot » and « important ». Expected: a struck space carries the line too, so the lines
cover the text from the start of « un » to the end of « important » without a hole, whichever of the
two passages holds the space. Proved for a case of « Texte » and for « Modifier le paragraphe »,
which share the writer.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext, textlayer
from fixtures import e07_pdfs, e45_pdfs


def _lines() -> list:
    with document.locked() as doc:
        return sorted((pymupdf.Rect(d["rect"]) for d in doc[0].get_drawings()
                       if not d.get("fill") and d["items"] and all(i[0] == "l" for i in d["items"])),
                      key=lambda r: r.x0)


def _words(*names) -> list:
    with document.locked() as doc:
        words = doc[0].get_text("words")
    return [next(pymupdf.Rect(w[:4]) for w in words if w[4] == n) for n in names]


def _write(where: str, texts: tuple) -> None:
    document.close()
    if where == "paragraphe":
        document.open_bytes(e07_pdfs.CASES["rapport"]["build"](), name="b05.pdf")
        blk = next(b for b in richtext.analyze(0)["blocks"] if b["type"] == "paragraphe")
        s = blk["spans"][0]
        p = {"font": s["font_id"], "size": s["size"], "italic": False, "underline": False, "color": s["color"]}
        passages = [{**p, "text": texts[0], "bold": False, "strike": True},
                    {**p, "text": texts[1], "bold": True, "strike": True}]
        richtext.edit(0, [ln["rect"] for ln in blk["lines"]], passages, revision=document.info()["revision"],
                      mode="paragraphe")
        return
    document.open_bytes(e45_pdfs.blank_pdf(), name="b05.pdf")
    p = {"font": "helv", "size": 20, "color": "#000000", "italic": False, "underline": False}
    runs = [{**p, "text": texts[0], "bold": False, "strike": True},
            {**p, "text": texts[1], "bold": True, "strike": True}]
    top = {k: runs[0].get(k) for k in ("font", "size", "color", "bold", "italic", "underline", "strike",
                                        "highlight")}
    textlayer.add({"page": 0, "x": 72, "y": 100, "text": "".join(r["text"] for r in runs), **top, "runs": runs})


@pytest.mark.parametrize("texts", [("Zorglub mot ", "Xylophone"), ("Zorglub mot", " Xylophone")],
                         ids=["space_in_the_first", "space_in_the_second"])
@pytest.mark.parametrize("where", ["texte", "paragraphe"])
def test_the_strike_has_no_hole_over_the_space_between_two_passages(where, texts):
    _write(where, texts)
    un, important = _words("Zorglub", "Xylophone")
    lines = [r for r in _lines() if r.x1 > un.x0 - 1 and r.x0 < important.x1 + 1
             and un.y0 < r.y0 < un.y1]
    assert lines, _lines()
    assert lines[0].x0 <= un.x0 + 0.5 and lines[-1].x1 >= important.x1 - 0.5, (lines, un, important)
    holes = [(a, b) for a, b in zip(lines, lines[1:]) if b.x0 > a.x1 + 0.5]
    assert holes == [], (holes, lines)
