"""Step 37, recipe point 5 (« PurePDF.command » starts the editor by a double click), validator
t2: the kit put in a folder whose name holds a « / » in the Finder does not start.

Defect: the Finder shows as « / » what the disk of a Mac writes « : » in a name (a folder
« Essais 26/11 » is ``Essais 26:11`` for bash and Python). ``PurePDF.command`` gives the editor
its packages by ``export PYTHONPATH="$SUPPORT:$RUNTIME/site"``, and Python cuts ``PYTHONPATH`` at
every « : »: with the kit in ``~/Documents/Essais 26:11/``, the entries Python reads are
``~/Documents/Essais 26`` and ``11/PurePDF-Mac_v.../support/...``, none of them the folder of the
packages (``support/runtime/arm64/site``): fastapi, pymupdf and the rest are not found, the editor
and its child stop on an ImportError. A date in a folder name is a likely name for a trial.

The test lays a kit out as tests/test_e37_kit.py does (the real ``.command``, the stand-ins of the
tools of macOS first in ``PATH``, a fake portable Python), in a folder named ``Essais 26:11``: the bash
of Git writes the « : » of a name as U+F03A on the disk of Windows and reads it back as « : », as
the Mac does for the « / » of the Finder. The fake ``python3`` checks, as Python would, each entry of
``PYTHONPATH`` cut at « : ». Expected: the editor is started, and every entry of its ``PYTHONPATH``
(if it has one) is a folder that exists.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAC = ROOT / "packaging" / "mac"
LAUNCH = "PurePDF.command"


def _bash() -> str | None:
    if os.name != "nt":
        return "/bin/bash"
    git = shutil.which("git")
    candidates = [Path(git).resolve().parents[1] / "bin" / "bash.exe"] if git else []
    candidates.append(Path(r"C:\Program Files\Git\bin\bash.exe"))
    return next((str(c) for c in candidates if c.is_file()), None)


BASH = _bash()
STUBS = {
    "sw_vers": 'if [ "${1:-}" = "-productVersion" ]; then echo 14.5; else printf "ProductVersion:\\t14.5\\n"; fi',
    "uname": 'if [ "${1:-}" = "-m" ]; then echo arm64; else echo Darwin; fi',
    "sysctl": 'echo ""',
    "xattr": 'echo "xattr $*" >> "$STUB_LOG"',
    "osascript": 'echo "osascript $*" >> "$STUB_LOG"',
    "open": 'echo "open $*" >> "$STUB_LOG"',
}
# python3 of the kit: writes down how it was called and, for the start of the editor, each entry
# of PYTHONPATH as Python reads it (cut at ":") with whether that folder exists
FAKE_PYTHON = """#!/bin/bash
echo "python3 $*" >> "$STUB_LOG"
if [ "${3:-}" = "pip" ]; then
    while [ $# -gt 0 ]; do [ "$1" = "--target" ] && mkdir -p "$2" && touch "$2/installed"; shift; done
    exit 0
fi
if [ -n "${PYTHONPATH:-}" ]; then
    IFS=':' read -ra entries <<< "$PYTHONPATH"
    for e in "${entries[@]}"; do
        if [ -d "$e" ]; then echo "entry ok $e" >> "$STUB_LOG"; else echo "entry missing $e" >> "$STUB_LOG"; fi
    done
fi
exit 0
"""


def _posix(path: Path) -> str:
    return str(path).replace("\\", "/")


@pytest.mark.skipif(BASH is None, reason="no bash of Git on this PC")
def test_the_kit_in_a_folder_named_with_a_slash_in_the_finder_starts_the_editor(tmp_path):
    # « Essais 26/11 » in the Finder: Essais 26:11 on the disk of a Mac (U+F03A here, read « : » by bash)
    kit = tmp_path / "Essais 26\uf03a11" / "PurePDF-Mac_v9.99"
    support = kit / "support"
    (support / "wheels").mkdir(parents=True)
    (support / "python").mkdir()
    (kit / LAUNCH).write_bytes((MAC / LAUNCH).read_bytes().replace(b"\r\n", b"\n"))
    (support / "version.txt").write_text("9.99\n", encoding="utf-8")
    (support / "requirements.txt").write_text("pymupdf==2.1\n", encoding="utf-8")
    (support / "lancer.py").write_text("", encoding="utf-8")
    archive = support / "python" / "cpython-3.12.16+20261124-aarch64-apple-darwin-install_only.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        data = FAKE_PYTHON.encode()
        info = tarfile.TarInfo("python/bin/python3")
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, body in STUBS.items():
        (stubs / name).write_bytes(f"#!/bin/bash\n{body}\n".encode())
    seen = subprocess.run([BASH, "-c", 'cd "$1" && pwd', "_", _posix(stubs)], capture_output=True, text=True)
    log = tmp_path / "appels.txt"
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "EDITEUR_PDF_KIT_PATH": seen.stdout.strip(), "HOME": _posix(home),
           "STUB_LOG": _posix(log), "TMPDIR": _posix(tmp_path)}
    env.pop("PYTHONPATH", None)
    # the path as bash names it: the U+F03A of the disk spelt « : », as the Mac spells it
    script = _posix(kit / LAUNCH).replace("", ":")
    seen_kit = subprocess.run([BASH, "-c", 'cd "$(dirname "$1")" && pwd', "_", script], capture_output=True)
    assert seen_kit.returncode == 0 and b"Essais 26:11/" in seen_kit.stdout, seen_kit
    out = subprocess.run([BASH, script], env=env, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    calls = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    assert [c for c in calls if "lancer.py" in c], (out.returncode, calls)   # the editor is started
    missing = [c[len("entry missing "):] for c in calls if c.startswith("entry missing ")]
    assert not missing, ("PYTHONPATH of the editor, cut at « : » as Python cuts it, names folders that "
                         f"do not exist: {missing}")
