"""Step 18, ergonomy: the help and argument errors of ``sign.py`` are shown to the human in English.

Defect: ``sign.py`` is a command the human types (docs/installation.md), its description and the
help of its sub commands are in French, but argparse adds its own English text: ``sign.py``
without a command prints « error: the following arguments are required: command »,
``sign.py verify`` without a file « the following arguments are required: file », a mistyped
command « invalid choice: 'foo' (choose from create, export, verify) », and ``sign.py -h``
mixes « positional arguments », « options » and « show this help message and exit » with the
French help lines.

Expected: what sign.py prints to the human on a wrong or missing argument, and its help, is in
French (any wording).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SIGN = ROOT / "packaging" / "sign.py"
ENGLISH = ("the following arguments are required", "invalid choice", "positional arguments",
           "show this help message and exit", "usage:", ": error:", "expected one argument",
           "unrecognized arguments")

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


@pytest.mark.parametrize("args", [[], ["verify"], ["export"], ["foo"], ["create", "de trop"], ["-h"]],
                         ids=["no command", "verify without file", "export without file",
                              "mistyped command", "argument too many", "help"])
def test_sign_py_speaks_french_on_a_wrong_argument_and_in_its_help(args):
    done = subprocess.run([sys.executable, str(SIGN), *args], capture_output=True,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, cwd=ROOT, timeout=60)
    out = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
    assert out.strip(), "sign.py printed nothing"
    found = [phrase for phrase in ENGLISH if phrase in out]
    assert not found, out
