"""Step 18, defect B02: a failure of ``sign.py`` shows the raw PowerShell error record.

Defect: ``sign.py verify`` of a file that does not exist, or ``sign.py export`` into a folder
that does not exist, prints after « échec : PowerShell a échoué : » the whole error record of
PowerShell: the line of the internal script (``$env:EPDF_FILE``), the ``~~~~`` underline,
``CategoryInfo`` and ``FullyQualifiedErrorId``, cut at 500 characters in the middle of a word
(``_ps`` of ``packaging/sign.py``). Recipe point 6 asks a failure said plainly.

Expected: an error said plainly, in French, that names the file or folder given, without the
internals of the script nor the PowerShell error record; and any other PowerShell failure (one
place, ``_ps``, for every subcommand and the signing of the build) without the record either.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from test_e18_signature import cert, sign, subject  # noqa: F401  (test certificate, removed at the end)

ROOT = Path(__file__).resolve().parents[1]
SIGN = ROOT / "packaging" / "sign.py"
INTERNALS = ("EPDF_", "CategoryInfo", "FullyQualifiedErrorId", "~~~~", "+ ")

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def _run(*args: str):
    return subprocess.run([sys.executable, str(SIGN), *args], capture_output=True, encoding="utf-8",
                          errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=180)


def _plain(stderr: str) -> None:
    assert stderr.startswith("échec"), stderr
    assert not [w for w in INTERNALS if w in stderr], stderr


def test_verify_of_a_missing_file_says_it_plainly(tmp_path):
    missing = tmp_path / "absent.exe"
    done = _run("verify", str(missing))
    assert done.returncode != 0, (done.returncode, done.stderr)
    _plain(done.stderr)
    assert str(missing) in done.stderr and "introuvable" in done.stderr, done.stderr


def test_export_into_a_missing_folder_says_it_plainly(subject, cert, tmp_path):
    folder = tmp_path / "absent"
    done = _run("--subject", subject, "export", str(folder / "EditeurPDF.cer"))
    assert done.returncode != 0, (done.returncode, done.stderr)
    _plain(done.stderr)
    assert str(folder) in done.stderr and "introuvable" in done.stderr, done.stderr


def test_any_other_powershell_failure_keeps_only_its_message():
    with pytest.raises(sign.SigningError) as raised:
        sign._ps("throw 'boom of the test'")
    text = str(raised.value)
    assert "boom of the test" in text, text
    assert not [w for w in INTERNALS if w in text], text
