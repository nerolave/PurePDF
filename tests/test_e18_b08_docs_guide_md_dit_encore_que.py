"""Step 18, ergonomy: docs/guide.md still says the decision is not to sign the exe.

Defect: the section « L'exécutable, pour un autre PC » of docs/guide.md, the guide the human
reads to build EditeurPDF.exe, still says « un exécutable non signé n'y démarre pas. La décision
du 14 novembre 2026 est de ne pas le signer », and never points to docs/installation.md. Since
step 18, the same ``build.py`` command it gives signs the exe whenever the certificate exists,
and docs/installation.md says the signature does not lift the Smart App Control of this PC
(while « non signé n'y démarre pas » lets the reader think a signed exe would start).

Expected: that section no longer gives the decision not to sign as the current state, or it
points to docs/installation.md for the signature (either fix passes).
"""

from __future__ import annotations

from pathlib import Path

import pytest

# B08 fixed by step 14 (docs/guide.md, recipe point 14): strict xfail marker removed.

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "guide.md"
TITLE = "## L'exécutable, pour un autre PC"


def _section() -> str:
    text = GUIDE.read_text(encoding="utf-8")
    assert TITLE in text, "section of the exe not found in docs/guide.md"
    rest = text.split(TITLE, 1)[1]
    return rest.split("\n## ", 1)[0]


def test_the_guide_does_not_keep_the_exe_unsigned_without_pointing_to_the_signature():
    section = _section()
    assert "build.py" in section  # the decor: the section gives the build command
    assert "installation.md" in section or "ne pas le signer" not in section, section
