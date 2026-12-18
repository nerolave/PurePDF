"""Step 37, B06 (ergonomics pass t1): geste 18 of the test sheet.

Defect: the sheet said « le fichier écrit s'ouvre ensuite dans Aperçu », which reads as if the
editor opened it; the editor opens nothing by itself. Expected: the sheet asks the friend to open
the written file in Aperçu himself, then says what he must see there.
"""

from __future__ import annotations

import re
from pathlib import Path

SHEET = Path(__file__).resolve().parents[1] / "docs" / "essai_mac.md"


def test_geste_18_asks_the_friend_to_open_the_file_in_apercu_himself():
    blocks = re.split(r"\n\s*\n", SHEET.read_text(encoding="utf-8"))
    geste = next(b for b in blocks if re.match(r"\s*\[ \] 18\.", b))
    assert "s'ouvre ensuite dans" not in geste, geste
    assert re.search(r"Ouvrez[^.]*Aperçu", geste), geste
