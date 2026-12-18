"""Step 65, point 9 (45 B15): a space at the edge of a highlighted and struck passage keeps its fill and line.

Before the fix, a fill or a line was drawn from letters only: in « aaa bbb ccc ddd », with « aaa » and
« bbb » left plain and the two spaces after them highlighted and struck (as the case of « Texte »
shows them), the PDF drew one fill and one line from « ccc » to « ddd », the space alone between
« aaa » and « bbb » and the space before « ccc » left bare. Expected: each highlighted space has a
fill and each struck space a line, the letters of « aaa » and « bbb » none (45 B06).
"""

from __future__ import annotations

import pymupdf

from app.engine import document, textlayer
from fixtures import e45_pdfs

PINK = "#f8bbd0"


def _drawn() -> tuple[list, list]:
    want = tuple(int(PINK[i:i + 2], 16) / 255 for i in (1, 3, 5))
    with document.locked() as doc:
        drawings = doc[0].get_drawings()
    fills = [pymupdf.Rect(d["rect"]) for d in drawings
             if d.get("fill") and all(abs(a - b) < 0.01 for a, b in zip(d["fill"], want))]
    lines = [pymupdf.Rect(d["rect"]) for d in drawings
             if not d.get("fill") and d["items"] and all(i[0] == "l" for i in d["items"])]
    return fills, lines


def _covers(rects: list, x: float, y0: float, y1: float) -> bool:
    return any(r.x0 <= x <= r.x1 and r.y1 >= y0 and r.y0 <= y1 for r in rects)


def test_the_spaces_at_the_edge_of_a_passage_keep_their_fill_and_their_line():
    document.close()
    document.open_bytes(e45_pdfs.blank_pdf(), name="b15.pdf")
    p = {"font": "helv", "size": 20, "color": "#000000", "bold": False, "italic": False, "underline": False}
    styled = {"strike": True, "highlight": PINK}
    runs = [{**p, "text": "aaa"}, {**p, "text": " ", **styled}, {**p, "text": "bbb"},
            {**p, "text": " ccc ddd", **styled}]
    top = {k: runs[0].get(k) for k in ("font", "size", "color", "bold", "italic", "underline", "strike",
                                        "highlight")}
    textlayer.add({"page": 0, "x": 72, "y": 100, "text": "".join(r["text"] for r in runs), **top, "runs": runs})
    with document.locked() as doc:
        words = {w[4]: pymupdf.Rect(w[:4]) for w in doc[0].get_text("words")}
    aaa, bbb, ccc, ddd = (words[n] for n in ("aaa", "bbb", "ccc", "ddd"))
    fills, lines = _drawn()
    y0, y1 = aaa.y0, aaa.y1
    for name, x in (("space after aaa", (aaa.x1 + bbb.x0) / 2), ("space before ccc", (bbb.x1 + ccc.x0) / 2),
                    ("ccc", (ccc.x0 + ccc.x1) / 2), ("ddd", (ddd.x0 + ddd.x1) / 2)):
        assert _covers(fills, x, y0, y1), (name, fills)
        assert _covers(lines, x, y0, y1), (name, lines)
    for name, word in (("aaa", aaa), ("bbb", bbb)):
        x = (word.x0 + word.x1) / 2
        assert not _covers(fills, x, y0, y1) and not _covers(lines, x, y0, y1), (name, fills, lines)
