"""B17: a long word without a space blocks the server for a time that grows as its square.

``richtext.insert`` (POST /api/richtext/insert, the "Texte" tool with bold, italic,
underline, an alignment or a line height) checks the written letters through
``textedit._letter_boxes``, which measures ``text[:i]`` again for each letter of a word:
a word of n letters costs n²/2 letter widths, under the document lock, so every other
request of the page (page image, analysis, undo) waits. Measured on this poste: 500
letters 1.4 s, 1000 letters 4.4 s, 2000 letters 17.5 s; 5000 letters, the limit the
route admits, would hold the lock for about two minutes (extrapolated, not measured).

Expected: an insertion of 2000 letters is answered, accepted or refused, in a few
seconds, like a text of 4000 letters cut into words (under 3 s here).
"""

from __future__ import annotations

import time

import pytest

from app.engine import document, richtext
from app.engine.document import DocumentError
from fixtures import e07_pdfs

LIMIT_S = 4.0
LETTERS = 1500  # 2000 measured 17.5 s to 19.4 s; 1500 still falls, in about 10 s


def test_a_long_letter_word_is_answered_in_a_few_seconds():
    document.open_bytes(e07_pdfs.CASES["rapport"]["build"](), name="rapport.pdf", discard=True)
    # precondition, read apart: the route admits this length (its limit is 5000)
    if richtext.MAX_TEXT < LETTERS:
        raise RuntimeError(f"precondition: the route admits {richtext.MAX_TEXT} letters only")
    word = "a" * LETTERS
    t0 = time.perf_counter()
    try:
        richtext.insert(0, 10, 10, word, "helv", 8, "#000000", bold=True)
    except DocumentError:
        pass  # a refusal is a correct answer; only the time is judged
    took = time.perf_counter() - t0
    assert took < LIMIT_S, f"a {LETTERS} letter word held the document lock {took:.1f} s"
