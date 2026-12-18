"""B06, recipe points 18 and 21: points 12 and 13 hold on the page turned by 90 degrees,
and after « Enregistrer sous » then reopening the written file.

Point 12: no old word in ``get_text(clip=old rect)``, the new text reads back, the
analysis gives it as one block at the same rank. Point 13: each written span has the
font, size, bold, italic and colour asked; the underlined passage has a stroke under it
(``get_drawings()``) as wide as the passage to 1 pt; centred lines have their middle at
the middle of the block to 1 pt; baselines are ``line_height * size`` apart to 0.5 pt.
Measured on the report (upright) and on the turned page, before and after saving.
"""

from __future__ import annotations

import re

import pymupdf
import pytest

from app.engine import document, richtext
from test_e07_richtext import norm, open_case, plain

_WORD = re.compile(r"[^\W_]+", re.UNICODE)
RED = "#cc1a1a"

# case -> (block index, font of the regular, bold and italic passages)
CASES = {
    "rapport": (2, {"r": "TimesNewRomanPSMT", "b": "TimesNewRomanPS-BoldMT", "i": "TimesNewRomanPS-ItalicMT"}),
    "tournee": (1, {"r": "Helvetica", "b": "Helvetica-Bold", "i": "Arial-ItalicMT"}),
}


def tokens(text: str) -> set:
    return {w.lower() for w in _WORD.findall(richtext.unfold(norm(text)))}


def passages(b):
    return (plain(b, "Voici ") + plain(b, "mot gras", bold=True, underline=True, color=RED)
            + plain(b, " puis bref remplissage assez long afin d'obtenir maintes coupures nettes avec ")
            + plain(b, "penché", italic=True)
            + plain(b, " ensuite quelques mots neufs finissant joliment cela."))


def check(index, fonts, old_rect, old_display, old_text, size, new_text):
    with document.locked() as doc:
        page = doc[0]
        # point 12
        assert not tokens(old_text) & tokens(page.get_text(clip=old_rect))
        assert norm(new_text) in norm(page.get_text())
        spans = [dict(s, dir=tuple(ln["dir"])) for blk in page.get_text("dict")["blocks"]
                 for ln in blk.get("lines", []) for s in ln["spans"]]
        hit = page.search_for("mot gras")
        draws = [d for d in page.get_drawings() if d.get("color") and round(d["color"][0], 2) == 0.8]
    a = richtext.analyze(0)
    b = a["blocks"][index]
    assert b["text"] == norm(new_text)

    # point 13: font, size, bold, italic, colour of each written passage
    def span(text):
        found = [s for s in spans if text in s["text"].replace("\xa0", " ")]
        assert found, text
        return found[0]

    for text, key, flag, color in (("Voici", "r", 0, "#000000"), ("mot gras", "b", 16, RED),
                                   ("penché", "i", 2, "#000000"), ("remplissage", "r", 0, "#000000")):
        s = span(text)
        assert s["font"] == fonts[key], (text, s["font"])
        assert round(s["size"], 1) == size
        assert (s["flags"] & 18) == flag, (text, s["flags"])
        assert "#%06x" % s["color"] == color
    # the underline: one stroke, as wide as the passage along the line, to 1 pt
    assert len(hit) == 1 and len(draws) == 1
    d, t = draws[0]["rect"], hit[0]
    along = (d.x0, d.x1, t.x0, t.x1) if b["dir"][0] else (d.y0, d.y1, t.y0, t.y1)
    assert along[0] == pytest.approx(along[2], abs=1) and along[1] == pytest.approx(along[3], abs=1)
    # centred: middle of each line at the middle of the old block (it keeps its width)
    assert len(b["lines"]) >= 3
    mid = (old_display[0] + old_display[2]) / 2
    for ln in b["lines"]:
        r = ln["display_rect"]
        assert (r[0] + r[2]) / 2 == pytest.approx(mid, abs=1), ln["text"]
    # line height 1.5
    bases = [ln["baseline"] for ln in b["lines"]]
    for b0, b1 in zip(bases, bases[1:]):
        assert abs(b1 - b0) == pytest.approx(1.5 * size, abs=0.5)


@pytest.mark.parametrize("saved", [False, True], ids=["ouvert", "enregistre-sous"])
@pytest.mark.parametrize("name", list(CASES))
def test_points_12_and_13_hold(name, saved, tmp_path):
    index, fonts = CASES[name]
    a = open_case(name)
    b = a["blocks"][index]
    size = b["spans"][0]["size"]
    new = passages(b)
    new_text = "".join(p["text"] for p in new)
    assert not tokens(b["text"]) & tokens(new_text)
    richtext.edit(0, [ln["rect"] for ln in b["lines"]], new, align="centre", line_height=1.5,
                  revision=a["revision"])
    if saved:
        out = tmp_path / "copie.pdf"
        document.save(str(out))
        document.close()
        document.open_path(str(out))
        with document.locked() as doc:
            assert doc[0].rotation == (90 if name == "tournee" else 0)
    check(index, fonts, pymupdf.Rect(b["rect"]), b["display_rect"], b["text"], size, new_text)
