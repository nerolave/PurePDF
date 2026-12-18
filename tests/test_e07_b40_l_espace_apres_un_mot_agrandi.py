"""Tour 9 (``_gap``), recipe point 8 (the zone shows the text as it will be written): the
space after a word set larger is written as wide as a space of that larger size, though
the space itself belongs to the next, normal sized passage.

Defect: in the mixed 11 pt paragraph of the report, the user sets only "italique" to 20,
36 or 72 pt; the space after it stays in the 11 pt passage " et un passage rouge", and the
zone shows it 11 pt wide. On the page, the gap between "italique" and "et" is 5.0 pt at
20 pt (1.8 times the gap between two 11 pt words of the same paragraph), 7.2 pt at 36 pt
(3.3 times), 10.3 pt at 72 pt (6.5 times). Until tour 8 it equalled that gap. No letter
or space is lost: the text reads back right, only the gap is visibly too wide.

Expected: the gap after the larger word stays within 1.5 times the gap between two
normal words of the paragraph, as the zone shows it.
"""

from __future__ import annotations

import pytest

from app.engine import document, richtext
from test_e07_richtext import open_case, passages, rects


def _split(ps: list, word: str, **style) -> list:
    out, done = [], False
    for p in ps:
        i = -1 if done else p["text"].find(word)
        if i < 0:
            out.append(p)
            continue
        done = True
        if i:
            out.append(dict(p, text=p["text"][:i]))
        out.append(dict(p, text=word, **style))
        if p["text"][i + len(word):]:
            out.append(dict(p, text=p["text"][i + len(word):]))
    return out


def _gap(words: list, left: str, right: str) -> float:
    for a, b in zip(words, words[1:]):
        if a[4] == left and b[4] == right and abs(a[3] - b[3]) < 30:
            return b[0] - a[2]
    raise RuntimeError(f"no {left!r} followed by {right!r}")


@pytest.mark.parametrize("size", [20.0, 36.0, 72.0])
def test_the_space_after_a_larger_word_is_not_widened(size):
    a = open_case("rapport")
    b = next(x for x in a["blocks"] if x["text"].startswith("Ce paragraphe"))
    ps = passages(b, underline=False)
    # precondition: "italique" is followed by " et" in the next passage, of the paragraph size
    holder = next(i for i, p in enumerate(ps) if "italique" in p["text"])
    if not ps[holder + 1]["text"].startswith(" et") or ps[holder + 1]["size"] != ps[0]["size"]:
        raise RuntimeError(f"unexpected passages {ps!r}")
    richtext.edit(0, rects(b), _split(ps, "italique", size=size), revision=a["revision"],
                  align=b["align"], line_height=b.get("line_height"))
    with document.locked() as doc:
        words = doc[0].get_text("words")
    normal = _gap(words, "mêle", "un")
    after = _gap(words, "italique", "et")
    assert after <= 1.5 * normal, (round(after, 2), round(normal, 2))
