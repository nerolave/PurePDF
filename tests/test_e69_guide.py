"""Step 69, recette point 5: the guide says what changes about the JavaScript of a PDF (points 1, 2,
6, 7 and 8), in its section « Le JavaScript d'un PDF »."""

from __future__ import annotations

from pathlib import Path

GUIDE = Path(__file__).resolve().parents[1] / "docs" / "guide.md"


def _section() -> str:
    text = GUIDE.read_text(encoding="utf-8")
    start = text.index("### Le JavaScript d'un PDF")
    return " ".join(text[start:text.index("\n### ", start + 1)].split())


def test_the_guide_says_each_change_of_step_69():
    said = _section()
    for phrase in ("de nouveau bloqué",                                   # point 1
                   "une action qui ne se dit pas JavaScript",             # point 2
                   "« Détails du JavaScript » rouvre les détails",       # point 6
                   "amène sa page à l'écran et encadre l'endroit",        # point 7
                   "« Encadrer les champs de calcul »", "« fx »"):        # point 8
        assert phrase in said, phrase
