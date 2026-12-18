"""Step 37, recipe points 5 and 7 (validator, ergonomics pass t1): the editor that stops on an error.

Defect: when the editor itself fails (``lancer.py`` ends with a code other than 0: a package
that does not load on this Mac, a crash at start), ``PurePDF.command`` writes only the
Python output, in English, then « === <date> fin (code 1) ». Every other failure of the
launcher (Intel processor, old macOS, kit incomplete, installation failed) says what happened
in French in the Terminal and in an alert of macOS (``osascript``); this one, the likeliest on a
first trial, tells the friend nothing he can read, nor that he should send the relevé.

Expected: as for the other failures, a French sentence that says the editor stopped on an
error, in the Terminal (a line other than the « fin (code N) » one, naming the relevé or the
error) or in an alert of macOS.

Run as the kit tests do: the real ``.command`` by the bash of Git, the stand-ins of the tools of
macOS first in ``PATH`` (``EDITEUR_PDF_KIT_PATH``), a fake portable Python whose ``lancer.py``
run ends with code 1 after a traceback.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

import test_e37_kit as kit_tests

FAILING_PYTHON = """#!/bin/bash
echo "python3 $*" >> "$STUB_LOG"
case "$*" in
  *lancer.py*)
    echo 'Traceback (most recent call last):' >&2
    echo "ImportError: dlopen(_objc.cpython-312-darwin.so): symbol not found" >&2
    exit 1;;
esac
if [ "${3:-}" = "pip" ]; then
    while [ $# -gt 0 ]; do [ "$1" = "--target" ] && mkdir -p "$2" && touch "$2/installed"; shift; done
fi
exit 0
"""


@pytest.mark.skipif(kit_tests.BASH is None, reason="no bash of Git on this PC")
def test_an_editor_that_stops_on_an_error_is_told_in_french(tmp_path):
    bm = kit_tests.bm
    kit = tmp_path / "Mon kit"
    support = kit / "support"
    (support / "wheels").mkdir(parents=True)
    (support / "python").mkdir()
    bm._write(kit_tests.MAC / kit_tests.LAUNCH, kit / kit_tests.LAUNCH)
    (support / "version.txt").write_text("9.99\n", encoding="utf-8")
    (support / "requirements.txt").write_text("pymupdf==2.1\n", encoding="utf-8")
    (support / "lancer.py").write_text("", encoding="utf-8")
    archive = support / "python" / "cpython-3.12.16+20261124-aarch64-apple-darwin-install_only.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        data = FAILING_PYTHON.encode()
        info = tarfile.TarInfo("python/bin/python3")
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, body in kit_tests.STUBS.items():
        (stubs / name).write_bytes(f"#!/bin/bash\n{body}\n".encode())
    home = tmp_path / "home"
    home.mkdir()
    log = tmp_path / "appels.txt"
    env = {**os.environ, "EDITEUR_PDF_KIT_PATH": kit_tests._seen_by_bash(stubs), "HOME": kit_tests._posix(home),
           "STUB_LOG": kit_tests._posix(log), "STUB_MACOS": "14.5", "STUB_ARCH": "arm64",
           "STUB_PY": kit_tests._posix(Path(sys.executable))}
    env.pop("PYTHONPATH", None)
    out = subprocess.run([kit_tests.BASH, kit_tests._posix(kit / kit_tests.LAUNCH)], env=env,
                         capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    text = out.stdout.decode("utf-8", "replace")
    calls = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []

    # the decor: the editor was started and failed
    assert [c for c in calls if "lancer.py" in c], calls
    assert out.returncode != 0, text
    assert "ImportError" in text

    alert = [c for c in calls if c.startswith("osascript")]
    after = text.split("ImportError", 1)[1].splitlines()
    told = [line for line in after
            if line.strip() and "fin (code" not in line
            and any(w in line.lower() for w in ("erreur", "arrêté", "relevé", "problème"))]
    assert alert or told, ("the editor stopped with code %d and the friend only reads:\n%s"
                           % (out.returncode, "\n".join(text.splitlines()[-4:])))
