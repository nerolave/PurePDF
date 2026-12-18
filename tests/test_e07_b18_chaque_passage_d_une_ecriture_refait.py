"""B18: every passage of a write builds its font plan again, under the document lock.

``richtext.edit`` (POST /api/richtext/write) calls ``_plan`` once per passage, and each
call runs ``fonts.choose`` again: for an embedded font, ``fonts._resource_plan`` parses
its ToUnicode and widths and draws its letters on a throwaway page (``fonts._draws``),
about 20 ms per passage under cProfile, even when every passage has the same font and
variant. The route admits 2000 passages: a paragraph
whose words change colour (code coloured by a syntax highlighter, a text whose
keywords are coloured) or a forged request holds the lock, and with it every other
request of the page, for tens of seconds. Measured on this poste: 50 passages 0.8 s,
200 passages 3.2 s, 1000 passages 13.4 s.

Expected: a write of 1000 short passages in two colours of one font is answered,
accepted or refused, in a few seconds, as a text of 4000 letters in one passage is
(1.5 s measured, on a page of one short paragraph).
"""

from __future__ import annotations

import time

import pytest

from app.engine import document, richtext
from app.engine.document import DocumentError
from fixtures import e07_pdfs

LIMIT_S = 4.0
PASSAGES = 700  # 1000 measured 13.4 s to 15.5 s; 700 still falls, in about 10 s


def test_many_passages_of_one_font_are_answered_in_a_few_seconds():
    document.open_bytes(e07_pdfs.CASES["rapport"]["build"](), name="rapport.pdf", discard=True)
    a = richtext.analyze(0)
    b = next(x for x in a["blocks"] if x["type"] == "paragraphe")
    span = b["spans"][0]
    # precondition, read apart: the route admits this number of passages
    if richtext.MAX_PASSAGES < PASSAGES:
        raise RuntimeError(f"precondition: the route admits {richtext.MAX_PASSAGES} passages only")
    passages = [{"text": "mot ", "font": span["font_id"], "size": span["size"], "bold": False,
                 "italic": False, "color": "#000000" if i % 2 else "#c00000"} for i in range(PASSAGES)]
    t0 = time.perf_counter()
    try:
        richtext.edit(0, [ln["rect"] for ln in b["lines"]], passages, revision=a["revision"])
    except DocumentError:
        pass  # a refusal is a correct answer; only the time is judged
    took = time.perf_counter() - t0
    assert took < LIMIT_S, f"{PASSAGES} passages of one font held the document lock {took:.1f} s"
