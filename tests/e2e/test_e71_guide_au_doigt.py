"""Step 71, point 10: the guide says in one sentence what the finger does, by the charter.

Recipe: .claude/conv/editeur-pdf/recettes/71.md. The sentence sits under « Au doigt » in
« La fenêtre »; it names what the tests of the step prove, nothing out of the recipe (two fingers,
the pen), no dash of punctuation, a no-break space before « : » and « ; » (R11 and R13 of
docs/charte-redaction.md).
"""

from __future__ import annotations

import re
from pathlib import Path

GUIDE = Path(__file__).resolve().parents[2] / "docs" / "guide.md"


def _section() -> str:
    text = GUIDE.read_text(encoding="utf-8")
    start = text.index("### Au doigt")
    return text[start:text.index("\n#", start + 1)]


def test_the_guide_says_what_the_finger_does_in_one_sentence():
    body = _section().split("\n", 1)[1].strip()
    assert body.count(".") == 1 and body.endswith("."), body  # one sentence
    for said in ("écran tactile", "zone de texte", "zone à masquer", "« Sélectionner »", "« Main »",
                 "appui long sur une vignette", "défiler la page"):
        assert said in body, said
    assert not re.search(r"deux doigts|stylet|pincer", body, re.I)
    assert not re.search(r" [–—-] |[–—]", body)
    assert not re.search(r" [:;?!]", body)
