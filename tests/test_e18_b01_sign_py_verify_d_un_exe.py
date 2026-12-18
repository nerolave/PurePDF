"""Step 18, defect B01: ``sign.py verify`` of an exe that is not signed.

Defect: the human who relies on ``docs/installation.md`` (« Relire la signature d'un exe ») and
reads an exe that is not signed (built with ``--unsigned``, or before signing) sees
``signataire : None None ; chaîne : OK``: Python's ``None`` printed twice, and a chain said OK
although no signature, hence no chain, was read (``packaging/sign.py``, branch verify).

Expected: without a signature, the output says there is no signer, never shows ``None`` and never
says the chain is OK.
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


def test_verify_of_an_unsigned_exe_says_no_signer_without_none_nor_chain_ok(tmp_path):
    exe = tmp_path / "EditeurPDF.exe"
    shutil.copyfile(RUNW, exe)
    done = subprocess.run([sys.executable, str(SIGN), "verify", str(exe)], capture_output=True,
                          encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=180)
    out = done.stdout
    assert done.returncode == 0 and "NotSigned" in out, (done.returncode, out, done.stderr)
    assert "None" not in out, out
    assert "chaîne : OK" not in out, out
    assert "aucun signataire" in out, out
