"""B04, recipe point 17: in line mode only the chosen line changes. The other lines of
the block keep their text and their rectangle to 0.1 pt (point 16, ``get_text("words")``
before and after), and the new line keeps the baseline of the old one to 0.5 pt.

Measured for each line of the first paragraph of the report and of the centred
paragraph of the aligned page.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import richtext
from test_e07_richtext import lines_of, open_case, plain, words

CASES = [("rapport", 2, i) for i in range(3)] + [("alignes", 0, i) for i in range(3)]


@pytest.mark.parametrize("name,index,line", CASES, ids=[f"{n}-{b}-{i}" for n, b, i in CASES])
def test_other_lines_keep_text_and_rectangle(name, index, line):
    a = open_case(name)
    b = a["blocks"][index]
    chosen = b["lines"][line]
    band = pymupdf.Rect(chosen["rect"])
    others = [(ln["text"], pymupdf.Rect(ln["rect"])) for i, ln in enumerate(b["lines"]) if i != line]
    other_words = [(w, r) for w, r in words() if not r.intersects(band)]
    richtext.edit(0, [chosen["rect"]], plain(b, "ligne neuve"), revision=a["revision"], mode="ligne")

    after = richtext.analyze(0)["blocks"][index]["lines"]
    assert len(after) == len(b["lines"])
    for i, ln in enumerate(after):
        if i == line:
            assert ln["text"] == "ligne neuve"
            assert ln["baseline"] == pytest.approx(chosen["baseline"], abs=0.5)
            continue
        text, rect = others.pop(0)
        assert ln["text"] == text
        assert all(abs(x - y) <= 0.1 for x, y in zip(ln["rect"], rect)), (i, ln["rect"], list(rect))
    now = words()
    for w, r in other_words:
        assert any(w == w2 and all(abs(x - y) <= 0.1 for x, y in zip(r, r2)) for w2, r2 in now), (w, r)
    assert lines_of(after[0]["text"][:6])  # the block still reads as one block
