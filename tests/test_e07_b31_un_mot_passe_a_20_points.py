"""B31, recipe points 9, 13 and 15: a passage of any allowed size (2 to 144 pt) inside a
paragraph is written and read back at its size, or refused by a message that says why.

Defect: on the mixed 11 pt paragraph of the report, a word of the middle (or the bold
passage) set to 20 pt made the whole write fail with the generic message: the written
text left the space before the larger passage as a gap, and a reader that guesses spaces
from the gaps measures them against the size of the next letter, so "Ce paragraphe" was
read back "Ceparagraphe" and the check after the write refused it ("the new text cannot
be read back", code operation_failed).

Expected: the write passes, the block reads back its text with its spaces, every word of
the changed passage at its size times the reduction factor (point 15, said by
``reduced``); or the engine refuses with a richtext_ code that the page turns into its own
French message, never operation_failed. Covered at 20, 28 and 48 pt on a middle word and
on the bold passage, and at 6 pt.
"""

from __future__ import annotations

import pathlib
import re

import pytest

from app.engine import document, richtext
from app.engine.document import DocumentError
from test_e07_richtext import norm, open_case, passages, rects

ROOT = pathlib.Path(__file__).resolve().parents[1]
CODES = set(re.findall(r"^\s*(richtext_\w+):", (ROOT / "app/static/richtext.js").read_text("utf-8"), re.M))
CASES = {"mot": ("Ce paragraphe mêle", "paragraphe"), "gras": ("un passage gras", "un passage gras")}


def _cut(b: dict, around: str, word: str, size: float) -> list:
    """The passages of ``b`` with ``word`` (found inside ``around``) at ``size``."""
    text = "".join(s["text"] for s in b["spans"])
    lo = text.index(around) + around.index(word)
    hi = lo + len(word)
    out, pos = [], 0
    for p in passages(b, underline=False):
        e = pos + len(p["text"])
        a, z = max(pos, min(lo, e)), max(pos, min(hi, e))
        for x, y, big in ((pos, a, False), (a, z, True), (z, e, False)):
            if y > x:
                out.append({**p, "text": p["text"][x - pos:y - pos], **({"size": size} if big else {})})
        pos = e
    return out


def _sizes(word: str) -> list:
    with document.locked() as doc:
        raw = doc[0].get_text("dict")
    return [s["size"] for blk in raw["blocks"] for ln in blk.get("lines", []) for s in ln["spans"]
            if word in s["text"].split()]


@pytest.mark.parametrize("size", [20.0, 28.0, 48.0, 6.0])
@pytest.mark.parametrize("case", list(CASES))
def test_a_passage_of_another_size_is_written_or_refused_with_its_reason(case, size):
    a = open_case("rapport")
    b = next(x for x in a["blocks"] if "passage rouge" in x["text"])
    index = a["blocks"].index(b)
    around, word = CASES[case]
    new = _cut(b, around, word, size)
    try:
        out = richtext.edit(0, rects(b), new, revision=a["revision"], align=b["align"],
                            line_height=b.get("line_height"))
    except DocumentError as exc:
        assert exc.code != "operation_failed" and exc.code in CODES, (exc.code, str(exc))
        return
    got = richtext.analyze(0)["blocks"][index]
    problems = []
    if norm(got["text"]) != norm(b["text"]):
        problems.append(("text read back", b["text"], got["text"]))
    want = size * out["factor"]
    for w in word.split():
        if not any(abs(s - want) <= 0.1 for s in _sizes(w)):
            problems.append(("size of", w, want, _sizes(w)))
    if out["reduced"] != (out["factor"] < 1.0):
        problems.append(("reduction not said", out))
    assert not problems, problems
