"""Step 18, ergonomy: ``sign.py verify`` of an unsigned exe shows the PowerShell message meant for scripts.

Defect: on a copy of runw.exe (the binary that becomes EditeurPDF.exe, unsigned), the first
line printed is the StatusMessage of Get-AuthenticodeSignature as is: « Le fichier ... n'est pas
signé numériquement. Vous ne pouvez pas exécuter ce script sur le système actuel. Pour plus
d'informations sur l'exécution de scripts et la définition de stratégies d'exécution, voir la
rubrique about_Execution_Policies ... ». The human verifying an exe built with --unsigned is told
the file cannot run on this system and is sent to the execution policies of PowerShell, which
have nothing to do with an exe.

Expected: the line about an unsigned exe says it is not signed, without the script and execution
policy text of PowerShell (whatever the wording chosen).
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SIGN = ROOT / "packaging" / "sign.py"
RUNW = Path(importlib.util.find_spec("PyInstaller").origin).parent / "bootloader" / "Windows-64bit-intel" / "runw.exe"

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def test_verify_of_an_unsigned_exe_does_not_speak_of_scripts_and_execution_policies(tmp_path):
    exe = tmp_path / "EditeurPDF.exe"
    shutil.copy(RUNW, exe)
    done = subprocess.run([sys.executable, str(SIGN), "verify", str(exe)], capture_output=True,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, cwd=ROOT, timeout=180)
    out = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
    assert done.returncode == 0, out
    assert "NotSigned" in out or "pas signé" in out, out  # the decor: the file is read as unsigned
    assert "about_Execution_Policies" not in out, out
