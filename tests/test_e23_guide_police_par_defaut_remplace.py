"""Step 23, follow-up of B20 (RT1): the guide must say what the page says about a missing font.

Since B20, the warning of a reeditable text whose font is not installed says « la police par
défaut la remplace » (`app/static/overlay.js`). The part « Texte » of `docs/guide.md` still said
« la case le dit et propose la police par défaut », the passive wording B20 removed from the page.

Expected: the guide no longer says « propose la police par défaut », and both the guide and the
page say that the default font « remplace » the missing one.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "guide.md"
OVERLAY = ROOT / "app" / "static" / "overlay.js"


def _flat(path: Path) -> str:
    # The guide wraps its lines: join them so that a sentence reads in one piece.
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))


def test_guide_says_the_default_font_replaces_the_missing_one():
    page = _flat(OVERLAY)
    if "n'est pas installée sur ce PC" not in page:
        raise RuntimeError(f"precondition: the missing font warning is not in {OVERLAY}")
    assert "la police par défaut la remplace" in page, "the page no longer says the default font replaces"
    guide = _flat(GUIDE)
    assert "propose la police par défaut" not in guide, (
        "docs/guide.md still says the default font is proposed, the page says it replaces")
    assert re.search(r"police par défaut la remplace", guide), (
        "docs/guide.md does not say that the default font replaces the missing one")
