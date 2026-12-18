"""Step 18, defect B05: the reason given for « Éditeurs approuvés » (TrustedPublisher).

Defect (the TrustedPublisher store of this PC must not be touched): ``docs/installation.md`` states
as a fact « sans lui, Windows demande encore confirmation avant de lancer un exe de cet éditeur »,
without proof and probably wrong: the store governs the Authenticode policy (signed PowerShell
scripts, drivers, Office macros, ClickOnce).

Expected: the document says what is established (the root makes the chain valid: ``UnknownError``
observed here, ``Valid`` expected on the target PC), what the store governs to general knowledge,
and marks « non confirmé sur ce poste » the effect of both stores on a warning when launching the exe.
"""

from __future__ import annotations

import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "installation.md"


def _bullet(*words: str) -> str:
    text = DOC.read_text(encoding="utf-8")
    bullets = [line for line in text.splitlines() if line.startswith("* ") and all(w in line for w in words)]
    assert len(bullets) == 1, bullets
    return bullets[0]


def test_the_trustedpublisher_reason_is_not_an_unmarked_claim_about_launching_an_exe():
    bullet = _bullet("Éditeurs approuvés", "TrustedPublisher")
    about_exe = re.search(r"lancer un exe|lancement d'un exe|lancer l'exe|lancement de l'exe", bullet)
    assert not about_exe or "non confirmé sur ce poste" in bullet, bullet
    assert "PowerShell" in bullet and "pilotes" in bullet, bullet


def test_the_root_reason_says_what_was_observed_and_what_is_expected():
    bullet = _bullet("Autorités de certification racines de confiance", "Root")
    assert "UnknownError" in bullet and "Valid" in bullet and "observé" in bullet, bullet
