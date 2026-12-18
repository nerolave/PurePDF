"""Step 37, B07 (ergonomics pass t1): part 4 of LISEZMOI.txt.

Defect: part 4 announced « même avertissement la première fois » for the relevé, which macOS no
longer shows once the editor has run (``PurePDF.command`` removes the quarantine of the whole
folder). Expected: the warning is told as possible, not as certain.
"""

from __future__ import annotations

from pathlib import Path

LISEZMOI = Path(__file__).resolve().parents[1] / "packaging" / "mac" / "LISEZMOI.txt"


def test_part_4_tells_the_warning_of_the_report_as_possible_only():
    text = LISEZMOI.read_text(encoding="utf-8")
    part = text.split("4. Renvoyer le relevé", 1)[1].split("5. Désinstaller", 1)[0]
    assert "même avertissement la première" not in part, part
    assert "Si macOS" in part, part
