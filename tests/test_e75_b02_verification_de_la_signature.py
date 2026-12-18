"""Step 75, B02 (review of the diff): the command of docs/installation.md that checks the signature
named the folder of a first install only. After an upgrade from the Éditeur PDF, the editor stays in
``Programs\\EditeurPDF`` and the command found nothing.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_b02_the_signature_check_names_the_folder_kept_by_an_upgrade():
    text = (ROOT / "docs" / "installation.md").read_text(encoding="utf-8")
    part = re.split(r"\r?\n## ", text.split("## Installer le certificat sur le PC cible", 1)[1], maxsplit=1)[0]
    commands = [line for line in part.splitlines() if line.startswith("Get-AuthenticodeSignature")]
    assert any(r"$env:LOCALAPPDATA\Programs\EditeurPDF\PurePDF_v*.exe" in c for c in commands), commands
