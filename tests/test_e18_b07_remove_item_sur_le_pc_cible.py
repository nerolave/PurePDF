"""Step 18, defect B07: the removal on the target PC needs a thumbprint the reader may not have.

Defect: ``docs/installation.md`` gives ``Remove-Item Cert:\\LocalMachine\\...\\<empreinte>`` with
« empreinte affichée par sign.py create »: the human may not have kept that output, and the target
PC cannot compute it by ``sign.py`` (no repository, no key there).

Expected: the document also says where to read it again: the output of ``sign.py export``, and a
PowerShell command run on the target PC that reads it in the ``.cer``. The command is the one of
the document, run here on a ``.cer`` exported from a test certificate, and gives its thumbprint.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from test_e18_signature import cert, sign, subject  # noqa: F401  (test certificate, removed at the end)

DOC = Path(__file__).resolve().parents[1] / "docs" / "installation.md"
CER = r"C:\Users\Public\EditeurPDF.cer"

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def _removal_part() -> str:
    text = DOC.read_text(encoding="utf-8")
    start = text.index("Retirer le certificat du PC cible")
    return text[start:text.index("## ", start)]


def test_the_removal_says_where_to_read_the_thumbprint_again(cert, tmp_path):
    part = _removal_part()
    assert "sign.py export" in part, part
    commands = [line.strip() for block in re.findall(r"```powershell\n(.*?)```", part, re.S)
                for line in block.splitlines() if ".Thumbprint" in line and CER in line]
    assert len(commands) == 1, (commands, part)
    cer = tmp_path / "EditeurPDF.cer"
    sign.export(cer, cert)
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                           commands[0].replace(CER, str(cer))], capture_output=True, timeout=120)
    out = done.stdout.decode("utf-8", "replace").strip()
    assert done.returncode == 0 and out == cert, (commands[0], out, done.stderr.decode("utf-8", "replace"))
