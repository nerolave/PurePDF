"""Tools of the tests ``test_maj_mac_sec_*`` (no test here): a kit whose update waits to be put in
place, and stand-ins of mv, rm, cp, ln, mkdir and touch that stop ``PurePDF.command`` at a chosen call.

``STUB_WHAT`` says what the call number ``STUB_AT`` does: ``kill`` ends the command before it (a cut
of the Mac, the Terminal window closed), ``beside`` starts a second launch, held at its ``sw_vers``
until the first one ended (5 s at most). ``half``: the first rm of the version 1.0, folder or list
of files, is stopped in the middle of it. The real tool runs in every other case.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app import mise_a_jour_mac
from test_e37_kit import BASH, LAUNCH, STUBS, _posix, _seen_by_bash
from test_maj_mac import FAKE_PYTHON, NEXT, kit_files, kit_zip, listed

OLD = "1.0"
REPORT = "Relevé pour le développeur.command"
SHEET = "Fiche d'essai.txt"
TOOLS = ("mv", "rm", "cp", "ln", "mkdir", "touch")
WRAPPER = r"""#!/bin/bash
if [ "${STUB_WHAT:-}" = half ] && [ TOOL = rm ]; then
    for d in "$@"; do
        [ -d "$d" ] || case "$d" in */version.txt) d="${d%/*}" ;; esac
        [ -d "$d" ] || continue
        old="$(/usr/bin/grep -rl --include=version.txt '^1\.0$' "$d" | /usr/bin/head -n 1)"
        if [ -n "$old" ]; then
            /usr/bin/rm -rf "${old%/*}/python" "${old%/*}/lancer.py"
            echo "half $d" >> "$STUB_TRACE"
            kill -9 $PPID
            exit 1
        fi
    done
elif [ -n "${STUB_AT:-}" ]; then
    n=$(( $(/usr/bin/cat "$STUB_TRACE" 2>/dev/null | /usr/bin/wc -l) + 1 ))
    echo "TOOL $*" >> "$STUB_TRACE"
    if [ "$n" = "$STUB_AT" ]; then
        case "$STUB_WHAT" in
            kill) kill -9 $PPID; exit 1 ;;
            beside)
                STUB_AT= STUB_HOLD=1 /bin/bash "$STUB_KIT/PurePDF.command" > "$STUB_TRACE.b" 2>&1 < /dev/null &
                for i in $(/usr/bin/seq 20); do   # until it is held, has ended, or waits for the first one
                    [ -f "$STUB_TRACE.held" ] && break
                    kill -0 $! 2>/dev/null || break
                    /usr/bin/sleep 0.1
                done ;;
        esac
    fi
fi
exec /usr/bin/TOOL "$@"
"""
HOLD = r"""if [ -n "${STUB_HOLD:-}" ]; then
    : > "$STUB_TRACE.held"
    for i in $(/usr/bin/seq 50); do [ -f "$STUB_TRACE.go" ] && break; /usr/bin/sleep 0.1; done
fi
"""


def files(version: str) -> dict[str, bytes]:
    """Every file of the kit ``version``, as build_mac.py lays them."""
    return listed({**kit_files(version), REPORT: f"#!/bin/bash\n# {version}\n".encode(),
                   "LICENSE.txt": f"licence {version}\n".encode()})


class Waiting:
    """The kit 1.0 already installed and used, the update ``NEXT`` unpacked in it, copied for each trial."""

    def __init__(self, base: Path, new: str = NEXT, extra: dict | None = None) -> None:
        self.base = base
        self.kit = base / "gabarit"
        for name, data in {**files(OLD), SHEET: b"[x] 1. filled\n"}.items():
            target = self.kit / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        runtime = self.kit / "support" / "runtime" / "arm64"
        (runtime / "python" / "bin").mkdir(parents=True)
        (runtime / "python" / "bin" / "python3").write_bytes(FAKE_PYTHON.encode())
        (runtime / "pret.txt").write_text("installed\n", encoding="ascii")
        (base / "apart").mkdir()
        kit_zip(base / "k.zip", new, listed({**files(new), **(extra or {})}))
        mise_a_jour_mac.stage(base / "k.zip", new, base / "apart")
        shutil.move(base / "apart" / "mise-a-jour", self.kit / "mise-a-jour")
        self.stubs = base / "stubs"
        self.stubs.mkdir()
        for name, body in STUBS.items():
            body = HOLD + body if name == "sw_vers" else body
            (self.stubs / name).write_bytes(f"#!/bin/bash\n{body}\n".encode())
        (self.stubs / "osascript").write_bytes(
            b'#!/bin/bash\necho "osascript $*" >> "$STUB_LOG"\n'
            b'case "$*" in *"display dialog"*) echo "${STUB_ANSWER:-}" ;; esac\n')
        for tool in TOOLS:
            (self.stubs / tool).write_bytes(WRAPPER.replace("TOOL", tool).encode())
        self.seen = _seen_by_bash(self.stubs)

    def copy(self, name: str) -> Path:
        kit = self.base / name / "Mon kit"
        shutil.copytree(self.kit, kit)
        return kit

    def launch(self, kit: Path, **extra) -> tuple[int, str, list[str], list[str]]:
        """(code, what the Terminal shows, « version call » of its Python, calls of the tools)."""
        log, trace = kit.parent / "appels.txt", kit.parent / "outils.txt"
        for path in (log, trace):
            path.unlink(missing_ok=True)
        env = {**os.environ, "EDITEUR_PDF_KIT_PATH": self.seen, "HOME": _posix(self.base), "STUB_LOG": _posix(log),
               "STUB_KIT": _posix(kit), "STUB_MACOS": "15.1", "STUB_ARCH": "arm64", "STUB_TRACE": _posix(trace),
               "STUB_PY": _posix(Path(sys.executable)), **{k: str(v) for k, v in extra.items()}}
        env.pop("PYTHONPATH", None)
        out = subprocess.run([BASH, _posix(kit / LAUNCH)], env=env, capture_output=True, timeout=240,   # 65 s alone, more under a full suite
                             stdin=subprocess.DEVNULL)
        calls = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
        short = [c.split()[0] + (" pip" if " -m pip " in c else " poser" if "--poser" in c else " lancer")
                 for c in calls if " python3 " in c]
        tools = trace.read_text(encoding="utf-8", errors="replace").splitlines() if trace.is_file() else []
        return out.returncode, out.stdout.decode("utf-8", "replace"), short, tools

    def each_step(self, trial, **extra) -> list:
        """``trial(kit, number, call)`` for every call of a tool in a launch, in kits of their own. With
        ``extra``, only the calls that a launch without it does not make first."""
        def steps(name, **more):
            _, out, _, calls = self.launch(self.copy(name), STUB_AT=9999, STUB_WHAT="kill", **more)
            assert len(calls) > 5, f"the stand-ins of the tools were not called: {out}"
            return [call.replace(f"/{name}/", "/") for call in calls]

        found, first = steps("temoin", **extra), 0
        if extra:
            usual = steps("temoin sans")
            while first < min(len(usual), len(found)) and usual[first] == found[first]:
                first += 1
        assert first < len(found), "no call of its own"
        with ThreadPoolExecutor(8) as pool:
            return list(pool.map(lambda n: trial(self.copy(f"pas{n}"), n, found[n - 1].replace(_posix(self.base), "")),
                                 range(first + 1, len(found) + 1)))


def in_place(kit: Path) -> str | None:
    path = kit / "support" / "version.txt"
    return path.read_text(encoding="ascii").strip() if path.is_file() else None


def faults(kit: Path, root: bool = True) -> list[str]:
    """What is absent or of another version than the one in place, among the files of its kit."""
    version = in_place(kit)
    if version is None:
        return ["support/version.txt absent"]
    found = []
    for name, data in files(version).items():
        path = kit / name
        if name in (SHEET, "support/fichiers.txt") or not (root or name.startswith("support/")):
            continue
        if not path.is_file():
            found.append(f"{name} absent")
        elif not name.endswith(".tar.gz") and path.read_bytes() != data:   # an archive holds its hour
            found.append(f"{name} is not the one of {version}")
    return found
