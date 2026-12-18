"""Step 72, point 7: the guide says in one sentence that two fingers zoom, by the charter.

Recipe: .claude/conv/editeur-pdf/recettes/72.md. The sentence sits under « À deux doigts », the
section after « Au doigt » (whose own sentence step 71 keeps free of two fingers); no dash of
punctuation, a no-break space before « : » and « ; » (R11 and R13 of docs/charte-redaction.md).
"""

from __future__ import annotations

import re
from pathlib import Path

GUIDE = Path(__file__).resolve().parents[2] / "docs" / "guide.md"


def test_the_guide_says_in_one_sentence_that_two_fingers_zoom():
    text = GUIDE.read_text(encoding="utf-8")
    start = text.index("### À deux doigts")
    assert text.index("### Au doigt") < start
    body = text[start:text.index("\n#", start + 1)].split("\n", 1)[1].strip()
    assert body.count(".") == 1 and body.endswith("."), body  # one sentence
    for said in ("écran tactile", "deux doigts", "zoomer", "dézoomer", "Ctrl et la molette"):
        assert said in body, said
    assert not re.search(r" [–—-] |[–—]", body)
    assert not re.search(r" [:;?!%]", body)
