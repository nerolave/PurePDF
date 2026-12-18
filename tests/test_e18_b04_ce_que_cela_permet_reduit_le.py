"""Step 18, defect B04: what the two stores give the holder of the key (recipe point 10).

Defect: ``docs/installation.md`` says « Ce que cela permet : sur ce PC cible, tout exe signé par
cette clé est approuvé ». A certificate in ``LocalMachine\\Root`` and ``LocalMachine\\TrustedPublisher``
with the code signing usage makes trusted any code signed by the key, not only exe: DLL, PowerShell
scripts, installers, for every account of the PC.

Expected: the paragraph says that any code signed by the key (exe, DLL, PowerShell scripts,
installers) is approved, for every account of the target PC; what it says of the « contraintes de
base » extension is what a test certificate made by ``sign.create`` carries.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from test_e18_signature import _ps, cert, subject  # noqa: F401  (test certificate, removed at the end)

DOC = Path(__file__).resolve().parents[1] / "docs" / "installation.md"


def _paragraph() -> str:
    text = DOC.read_text(encoding="utf-8")
    paragraphs = [p for p in text.split("\n\n") if "Ce que cela permet" in p]
    assert len(paragraphs) == 1, len(paragraphs)
    return paragraphs[0]


def test_what_the_holder_of_the_key_gets_is_not_narrowed_to_exe():
    paragraph = _paragraph()
    for word in ("tout code", "DLL", "scripts PowerShell", "installeurs", "tous les comptes"):
        assert word in paragraph, (word, paragraph)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_what_the_document_says_of_basic_constraints_is_what_the_certificate_carries(cert):
    read = _ps(r"""
        $c = Get-Item -LiteralPath (Join-Path Cert:\CurrentUser\My $env:E18_T)
        $u = $c.Extensions | Where-Object { $_.Oid.Value -eq '2.5.29.15' }
        ConvertTo-Json -Compress -InputObject ([pscustomobject]@{
            oids = @($c.Extensions | ForEach-Object { $_.Oid.Value }); usage = [int]$u.KeyUsages })""",
               t=cert)
    assert "2.5.29.19" not in read["oids"], read  # no basic constraints extension
    assert read["usage"] == 0x80, read  # digital signature only, no certificate signing (0x04)
    paragraph = _paragraph()
    assert "aucune extension « contraintes de base »" in paragraph, paragraph
    assert "non confirmé" in paragraph, paragraph
