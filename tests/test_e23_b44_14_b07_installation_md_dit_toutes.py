"""Step 23, B44 (step 14, B07): docs/installation.md says « Toutes les commandes se lancent
depuis la racine du dépôt » while several run on the target PC, which has no repository.

Expected: the first paragraph says the commands of this PC run from the root of the
repository, and that those of the target PC run there without it.
"""

from __future__ import annotations

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"


def test_first_paragraph_says_which_commands_run_on_this_pc_and_which_on_the_target_pc():
    text = (DOCS / "installation.md").read_text(encoding="utf-8")
    paragraphs = [p for p in re.split(r"\r?\n\r?\n", text) if p.strip() and not p.startswith("#")]
    if not paragraphs:
        raise RuntimeError("no paragraph in installation.md")
    first = re.sub(r"\s+", " ", paragraphs[0])
    print(first)
    assert "Toutes les commandes se lancent depuis la racine du dépôt" not in first
    assert "sur ce PC" in first and "racine du dépôt" in first, first
    assert "PC cible" in first and "sans dépôt" in first, first
