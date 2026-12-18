"""Step 23, B41 (step 14, B04): the signature check command aims at
%LOCALAPPDATA%\\Programs\\EditeurPDF, wrong for a user whose name has an accent, sent to
C:\\EditeurPDF by the installer (part "Un dossier sans accent").

docs/installation.md, "Installer le certificat sur le PC cible", Get-AuthenticodeSignature.

Expected: the document says the path depends on the folder chosen at the installation, and
gives the command for C:\\EditeurPDF too.
"""

from __future__ import annotations

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"


def test_signature_check_names_the_folder_chosen_at_the_installation():
    text = (DOCS / "installation.md").read_text(encoding="utf-8")
    heading = "## Installer le certificat sur le PC cible"
    if text.count(heading) != 1:
        raise RuntimeError(heading)
    part = re.split(r"\r?\n## ", text.split(heading, 1)[1], maxsplit=1)[0]
    if "Get-AuthenticodeSignature" not in part:
        raise RuntimeError("no Get-AuthenticodeSignature in the part")
    commands = [line.strip() for line in part.splitlines() if line.startswith("Get-AuthenticodeSignature")]
    print(commands)
    assert any(r"C:\PurePDF\PurePDF_v*.exe" in c for c in commands), commands
    assert any(r"$env:LOCALAPPDATA\Programs\PurePDF\PurePDF_v*.exe" in c for c in commands), commands
    assert "dossier choisi" in re.sub(r"\s+", " ", part), part
