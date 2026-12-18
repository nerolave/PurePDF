"""B15, recipe points 12, 13, 15, 16 and 17: a passage of another size inside a written
paragraph must not cut the block read back.

Defect: on an 11 pt paragraph of the report, a new text of several lines whose middle
passage is 16 pt was read back as two blocks, its last line merged into the next
paragraph: the spacing of each line was taken from the size of the line above, not from
the largest size of the line itself, and the analysis measured the raw distance between
baselines.

Expected: one block read back, its text the new text, at the same rank of the reading
order, each span at its size (times the reduction factor of point 15); the next
paragraph keeps its text and its words; no two written lines overlap. Covered for a
larger passage (16 pt), a smaller one (8 pt), and a larger passage in line mode, where
the line keeps its baseline (point 17) and is reduced when it does not fit between its
neighbours.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext
from test_e07_richtext import norm, open_case, passages, rects, words

INDEX = 2  # first body paragraph of the report; the mixed paragraph follows it
HEAD = "Un texte neuf écrit par le moteur sur plusieurs lignes, pour voir comment"
MIDDLE = " un passage d'une autre taille"
TAIL = " se place au milieu du paragraphe sans couper le bloc relu ni toucher le suivant."


def _passages(b: dict, size: float) -> list:
    base = passages(b)[0]
    return [{**base, "text": HEAD}, {**base, "text": MIDDLE, "size": size}, {**base, "text": TAIL}]


def _page_lines() -> list:
    """(rect, [(text, size)]) of every line of ``get_text("dict")``."""
    with document.locked() as doc:
        raw = doc[0].get_text("dict")
    out = []
    for blk in raw["blocks"]:
        for ln in blk.get("lines", []):
            spans = [(s["text"], s["size"]) for s in ln["spans"] if s["text"].strip()]
            if spans:
                out.append((pymupdf.Rect(ln["bbox"]), spans))
    return out


def _sizes_read(new: list, factor: float) -> list:
    """Problems of the sizes ``get_text("dict")`` reads for the words of each passage."""
    lines = _page_lines()
    problems = []
    for p in new:
        want = p["size"] * factor
        for word in p["text"].split():
            hits = [s for _r, spans in lines for t, s in spans if word in t.split()]
            if not any(abs(s - want) <= 0.1 for s in hits):
                problems.append((word, want, hits))
    return problems


@pytest.mark.parametrize("size", [16.0, 8.0], ids=["plus_grand", "plus_petit"])
def test_paragraph_with_a_passage_of_another_size_reads_back_as_one_block(size):
    a = open_case("rapport")
    b = a["blocks"][INDEX]
    following = a["blocks"][INDEX + 1]
    count = len(a["blocks"])
    band = pymupdf.Rect(b["rect"])
    next_words = [(w, r) for w, r in words(pymupdf.Rect(following["rect"])) if not r.intersects(band)]
    new = _passages(b, size)
    out = richtext.edit(0, rects(b), new, revision=a["revision"])

    after = richtext.analyze(0)
    problems = []
    if len(after["blocks"]) != count:
        problems.append(("block count", count, len(after["blocks"])))
    got = after["blocks"][INDEX]
    text = norm(HEAD + MIDDLE + TAIL)
    if norm(got["text"]) != text:
        problems.append(("text read back", text, got["text"]))
    if got["type"] != "paragraphe":
        problems.append(("type", got["type"]))
    if len(got["lines"]) < 2:
        problems.append(("one line only", got["lines"]))
    nxt = after["blocks"][INDEX + 1] if len(after["blocks"]) > INDEX + 1 else {"text": ""}
    if norm(nxt["text"]) != norm(following["text"]):
        problems.append(("next paragraph", following["text"], nxt["text"]))
    # each span of the analysis at its size
    want = {round(p["size"] * out["factor"], 1) for p in new}
    have = {s["size"] for s in got["spans"]}
    if not all(any(abs(w - h) <= 0.1 for h in have) for w in want):
        problems.append(("span sizes of the analysis", sorted(want), sorted(have)))
    problems += _sizes_read(new, out["factor"])
    # the written lines do not overlap one another
    mine = [r for r, spans in _page_lines() if any(t.strip() and t.strip().split()[0] in text.split()
                                                    for t, _s in spans) and r.intersects(pymupdf.Rect(got["rect"]))]
    for r1, r2 in zip(mine, mine[1:]):
        if r1.y1 > r2.y0 + 0.01 and r1.x1 > r2.x0 and r2.x1 > r1.x0:
            problems.append(("lines overlap", list(r1), list(r2)))
    now = words()
    for w, r in next_words:
        if not any(w == w2 and all(abs(x - y) <= 0.1 for x, y in zip(r, r2)) for w2, r2 in now):
            problems.append(("next word moved", w, list(r)))
    assert not problems, problems


def test_line_mode_with_a_larger_passage_keeps_the_baseline_and_fits_between_its_neighbours():
    a = open_case("rapport")
    b = a["blocks"][INDEX]
    line = 1
    chosen = b["lines"][line]
    others = [(ln["text"], pymupdf.Rect(ln["rect"])) for i, ln in enumerate(b["lines"]) if i != line]
    base = passages(b)[0]
    new = [{**base, "text": "ligne neuve avec"}, {**base, "text": " un passage agrandi", "size": 16.0},
           {**base, "text": " ici."}]
    out = richtext.edit(0, [chosen["rect"]], new, revision=a["revision"], mode="ligne")

    after = richtext.analyze(0)
    problems = []
    if len(after["blocks"]) != len(a["blocks"]):
        problems.append(("block count", len(a["blocks"]), len(after["blocks"])))
    got = after["blocks"][INDEX]["lines"]
    if len(got) != len(b["lines"]):
        problems.append(("line count", len(b["lines"]), [ln["text"] for ln in got]))
    else:
        mid = got[line]
        if norm(mid["text"]) != "ligne neuve avec un passage agrandi ici.":
            problems.append(("new line", mid["text"]))
        if abs(mid["baseline"] - chosen["baseline"]) > 0.5:
            problems.append(("baseline", chosen["baseline"], mid["baseline"]))
        for i, ln in enumerate(got):
            if i == line:
                continue
            text, rect = others.pop(0)
            if ln["text"] != text or not all(abs(x - y) <= 0.1 for x, y in zip(ln["rect"], rect)):
                problems.append(("other line", i, text, ln["text"], list(rect), ln["rect"]))
        # the new line touches neither neighbour
        r = pymupdf.Rect(mid["rect"])
        for i in (line - 1, line + 1):
            n = pymupdf.Rect(got[i]["rect"])
            if r.y0 < n.y1 - 0.01 and r.y1 > n.y0 + 0.01:
                problems.append(("overlaps line", i, list(r), list(n)))
    if out["reduced"] != (out["factor"] < 1.0):
        problems.append(("reduction not said", out))
    problems += _sizes_read(new, out["factor"])
    assert not problems, problems
