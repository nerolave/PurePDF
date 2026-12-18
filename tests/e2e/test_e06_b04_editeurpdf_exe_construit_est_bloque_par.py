"""B04 (step 06, major): each build of EditeurPDF.exe had another hash, judged anew by Windows.

Smart App Control is on on this PC (VerifiedAndReputablePolicyState=1) and judges each
unsigned executable by its hash: three builds in a row were refused (WinError 4551 at
CreateProcess, events 3077 of Microsoft-Windows-CodeIntegrity/Operational), because the
archive of the code was appended to the exe and the PE header carried the build time.
The human, who opens it by a double click, would be refused the same way.

Decision of the human (2026-11-14): no signature, the protection stays on, and no
search of a hash the control would let pass (the salt of the build is gone). The
editor is delivered on this PC by the pythonw launcher (test_e06_lanceur.py); the
exe stays built, for another PC.

Kept: EditeurPDF.exe has the same sha256 at every build whatever the code of app/
(deterministic build), proved by two builds from two copies whose app/ differs (a
comment and a statement), the code being in EditeurPDF.pkg beside it, which holds
every module of app. The launch of the build (``--serve 0``, no window) is a non
strict xfail on the refusal of Windows only (BlockedByWindows), whose verdict is not
stable.
"""

from __future__ import annotations

import hashlib
import secrets
import shutil
import threading
import time

import pytest
from PyInstaller.archive.readers import CArchiveReader

from fixtures import e06_exe_aides as aides
from fixtures.e06_exe_aides import BlockedByWindows, built, run_dir  # noqa: F401  (fixtures of the second test)

pytestmark = aides.exe_only

_IGNORED = shutil.ignore_patterns("__pycache__", "*.pyc", "dist", "build")


def _sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def other_copy():
    """A throwaway copy of the sources under tmp/exe-e06/, app/ changed by one comment line.

    A comment alone leaves the bytecode as it was, so a statement goes with it: the
    archive beside the exe has to differ, the exe must not.
    """
    folder = aides.EXE_ROOT / ("b04-" + secrets.token_hex(4))
    for top in ("app", "packaging", "requirements"):
        shutil.copytree(aides.COPY / top, folder / "src" / top, ignore=_IGNORED)
    # fix e06-licence: build.py stops without the text of the GNU AGPL beside the sources
    shutil.copy2(aides.COPY / "LICENSE.txt", folder / "src" / "LICENSE.txt")
    target = folder / "src" / "app" / "engine" / "structure.py"
    target.write_bytes(target.read_bytes() + b"# B04: one comment line, the code of app/ differs\n"
                       + b"B04_CHANGED = True\n")
    yield folder
    for _ in range(20):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            break
        time.sleep(0.5)


def _modules(pkg) -> set[str]:
    """The modules of the PYZ archive held by EditeurPDF.pkg."""
    archive = CArchiveReader(str(pkg))
    pyz = [name for name, entry in archive.toc.items() if entry[-1] == "z"]
    assert pyz, list(archive.toc)
    return set(archive.open_embedded_archive(pyz[0]).toc)


def test_the_hash_of_the_executable_does_not_depend_on_the_code_of_app(other_copy):
    # The hash is measured whatever the verdict of Windows on it (exit code 3 of a
    # refusal accepted here): the next test is the one that requires it to run.
    built = other_copy / "out-copy" / "PurePDF"
    other = other_copy / "out-other" / "PurePDF"
    accepted = (0, aides.build.REFUSED_EXIT)
    aides.run_build(aides.COPY, built, accepted=accepted)
    aides.run_build(other_copy / "src", other, accepted=accepted)
    # The two builds are of two different codes...
    assert aides.build.fingerprint(aides.COPY) != aides.build.fingerprint(other_copy / "src")
    # ...and give the same executable, byte for byte.
    assert _sha256(built / aides.build.EXE) == _sha256(other / aides.build.EXE)
    # The code lives in an archive beside the executable, never in it.
    assert (built / aides.build.names.pkg_name()).is_file()
    assert _sha256(built / aides.build.names.pkg_name()) != _sha256(other / aides.build.names.pkg_name())
    # The entry packaging/launcher.py (shared with the "Open with" command) still
    # brings every module of app into the bundle.
    wanted = {"app.__main__", "app.server", "app.window"}
    wanted |= {f"app.{package}.{path.stem}" for package in ("routes", "engine")
               for path in (aides.COPY / "app" / package).glob("*.py") if path.stem != "__init__"}
    assert wanted <= _modules(built / aides.build.names.pkg_name()), wanted - _modules(built / aides.build.names.pkg_name())


@pytest.mark.xfail(strict=False, raises=BlockedByWindows, reason="B04 : Windows peut bloquer l'exécutable non signé sur ce PC (verdict instable) ; livraison par le lanceur pythonw, décision de l'humain du 2026-11-14")
def test_the_build_is_let_run_by_windows(run_dir):  # noqa: F811
    import subprocess

    proc = aides.launch(run_dir, "--serve", "0", stdout=subprocess.PIPE,
                        creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        line = []
        reader = threading.Thread(target=lambda: line.append(proc.stdout.readline()), daemon=True)
        reader.start()
        reader.join(90)
        assert line and line[0].startswith(b"http://127.0.0.1:"), (line, proc.poll())
    finally:
        aides.kill(proc)
        if proc.stdout:
            proc.stdout.close()
    aides.no_exe_left(run_dir)
