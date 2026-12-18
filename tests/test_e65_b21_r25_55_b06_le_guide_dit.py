"""Step 65, B21 (recipe point 25, origin 55/B06).

The guide said that « Tout créer » refuses a field name that shows nothing, a refusal the screen can
never reach: the detection already clears such a name, so the proposal gets the default name. The
human chose on 2026-12-02 to remove that sentence and nothing else. The guides must no longer say
that the creation of fields refuses an invisible name; the refusal at renaming stays described.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDES = [ROOT / "docs" / "guide.md", ROOT / "docs" / "e55_guide.md"]


def test_the_guide_no_longer_says_tout_creer_refuses_an_invisible_name():
    for guide in GUIDES:
        text = guide.read_text(encoding="utf-8")
        assert "les refuse aussi" not in text, guide.name
        assert "« Tout créer », création de plusieurs champs" not in text, guide.name
        # The rest of the paragraph stays: the refusal at renaming and the detection.
        assert "est refusé au renommage d'un champ avec le message « Donnez un nom au champ. »" in text
        assert "La détection des champs ne propose plus de tels noms." in text
