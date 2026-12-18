"""Build the Windows executable of the editor (step 06).

Usage, with the Python of the project's ``.venv``::

    .venv\\Scripts\\python.exe packaging\\build.py [--dist <folder>] [--tessdata <folder>]

PyInstaller (``packaging/EditeurPDF.spec``) builds one folder without console.
The folder (default ``packaging/dist/PurePDF``, ignored by git) then receives:

* ``tessdata/`` with ``fra.traineddata`` and ``eng.traineddata``, copied from the
  first valid folder among ``--tessdata``, ``EDITEUR_PDF_TESSDATA`` and the
  ``tessdata`` folders found going up from ``packaging/``; without one the build
  stops before running PyInstaller;
* ``LICENCES.txt`` (written by the spec, see ``licences.py``);
* ``LICENSE.txt``: the licence of PurePDF, copied from the root of the repository, which the
  AGPL asks to give with the program; without it the build stops before PyInstaller;
* ``SOURCE-FINGERPRINT.txt``: the fingerprint of ``app/``, ``packaging/`` and
  ``requirements/`` the folder was built from (``fingerprint()``).

PyInstaller works in ``<parent of the folder>/build``; the result replaces the
folder only once complete.

The build is deterministic: the code goes to ``PurePDF_v<version>.pkg`` beside the exe
(see the spec) and the PE time stamp is fixed (``SOURCE_DATE_EPOCH``), so the hash
of ``PurePDF_v<version>.exe`` does not depend on the code. Once built, the exe is launched
once (``--serve 0``, no window) and stopped at once. Smart App Control blocks the
unsigned exe on the PC of the human, who refused both signing it and turning the
protection off (B04, 2026-11-14): the build then fails and says so, and points to
the launcher used on that PC (``pythonw.exe`` of the ``.venv``, see
``docs/guide.md``). The exe serves on another PC only.

Signing (step 18): when the self-signed certificate of ``sign.py`` is in
``Cert:\\CurrentUser\\My`` (or ``EDITEUR_PDF_SIGN_CERT`` names one), ``main()`` picks
it and the exe is signed right after it is moved into the folder and before it is
launched, so a refused exe is signed too. ``--unsigned`` builds as before step 18.
``build(dist, tessdata)`` itself only signs inside ``signing_with(thumbprint)``.

Installer (step 14): once the exe is in the folder (and signed), and before the
start check, ``main()`` has ISCC (Inno Setup 7) compile ``packaging/EditeurPDF.iss``
into ``PurePDF-Setup_v<version>.exe`` beside the folder (default ``packaging/dist/``), with
the list of the packed files ``PurePDF-Setup-manifest.txt``. Both are written
there only once the compile succeeded. The installer is produced even when Windows
then refuses the exe (exit code 3). ISCC is looked for by ``find_iscc()``; when it is
missing, the folder is built (and signed), then the build stops with exit code 4 and
says what to install. The lines of the installer go to stderr, so that the output of
the folder build stays as before. ``--no-installer`` builds the folder alone, as
before step 14; ``build(dist, tessdata)`` itself only compiles inside
``compiling_with(iscc)``.

Names (``names.py``): the exe and the installer carry ``__version__`` of
``app/__init__.py``, ``PurePDF_v1.02.exe`` in the folder ``PurePDF`` and
``PurePDF-Setup_v1.02.exe`` beside it. Before building, the installers of another
version, or unversioned (before 1.02), are removed from beside the folder; the exe of
another version goes with the old folder. ``main()`` ends by printing both final paths
on stderr.
"""

from __future__ import annotations

import argparse
import contextlib
import contextvars
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

PACKAGING = Path(__file__).resolve().parent
ROOT = PACKAGING.parent


def _load(name: str, module: str):
    spec = importlib.util.spec_from_file_location(module, PACKAGING / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


names = _load("names", "editeur_pdf_names")
NAME = names.NAME  # the folder of the build, the base of every file name
# PurePDF_v<version>.exe inside the folder, PurePDF-Setup_v<version>.exe beside it.
EXE = names.exe_name(ROOT)
DEFAULT_DIST = PACKAGING / "dist" / NAME
LANGUAGE_FILES = ("fra.traineddata", "eng.traineddata")
ENV_TESSDATA = "EDITEUR_PDF_TESSDATA"
FINGERPRINT_FILE = "SOURCE-FINGERPRINT.txt"
LICENSE_FILE = "LICENSE.txt"  # the licence of PurePDF; LICENCES.txt holds those of its components
_SOURCES = ("app", "packaging", "requirements")
_SKIPPED_DIRS = {"__pycache__", "dist", "build"}
# Fixed PE time stamp (2026-01-01 00:00 UTC): PyInstaller writes the build time otherwise.
BUILD_EPOCH = "1767225600"
# WinError of CreateProcess when an Application Control policy (Smart App Control) blocks the file.
BLOCKED_BY_POLICY = 4551
REFUSED_EXIT = 3  # exit code of build.py when Windows refused the built exe (2: any other failure)
NO_ISCC_EXIT = 4  # exit code of build.py when ISCC (Inno Setup) is not found
ENV_ISCC = "EDITEUR_PDF_ISCC"
ISS = PACKAGING / "EditeurPDF.iss"
INSTALLER = names.installer_name(ROOT)
MANIFEST = f"{NAME}-Setup-manifest.txt"  # OutputManifestFile of the .iss
_START_TIMEOUT = 90


class BuildError(Exception):
    pass


sign = _load("sign", "editeur_pdf_sign")
# Thumbprint of the certificate build() signs with; None: the exe is left unsigned.
_signing: contextvars.ContextVar[str | None] = contextvars.ContextVar("signing", default=None)


@contextlib.contextmanager
def signing_with(thumbprint: str | None):
    token = _signing.set(thumbprint)
    try:
        yield
    finally:
        _signing.reset(token)


class NoIsccError(BuildError):
    """ISCC.exe (Inno Setup) was not found: the folder is built, the installer is not."""


# ISCC that build() compiles the installer with; None: no installer; a NoIsccError: raised
# once the folder is built (and signed).
_compiling: contextvars.ContextVar[Path | NoIsccError | None] = contextvars.ContextVar(
    "compiling", default=None)


@contextlib.contextmanager
def compiling_with(iscc: Path | NoIsccError | None):
    token = _compiling.set(iscc)
    try:
        yield
    finally:
        _compiling.reset(token)


def iscc_candidates(environ=os.environ) -> list[Path]:
    """Where ISCC.exe is looked for after the variable, in order (the PATH comes last)."""
    candidates = [Path(r"C:\Program Files\Inno Setup 7\ISCC.exe")]
    bases = [environ.get("ProgramFiles"), environ.get("ProgramFiles(x86)")]
    if environ.get("LOCALAPPDATA"):
        bases.append(str(Path(environ["LOCALAPPDATA"]) / "Programs"))
    for version in (7, 6):
        candidates += [Path(base) / f"Inno Setup {version}" / "ISCC.exe" for base in bases if base]
    return list(dict.fromkeys(candidates))


def find_iscc(environ=os.environ) -> Path:
    """ISCC.exe: the variable, the folders of Inno Setup 7 then 6, then the PATH.

    Raises BuildError when the variable names a missing file, NoIsccError when none is found.
    """
    named = environ.get(ENV_ISCC)
    if named:
        if not Path(named).is_file():
            raise BuildError(f"{ENV_ISCC} désigne « {named} », qui n'est pas un fichier : "
                             "corrigez la variable ou retirez-la")
        return Path(named)
    candidates = iscc_candidates(environ)
    for path in candidates:
        if path.is_file():
            return path
    found = shutil.which("ISCC", path=environ.get("PATH", ""))
    if found:
        return Path(found)
    looked = "\n".join(f"  {path}" for path in candidates)
    raise NoIsccError(
        "ISCC.exe (Inno Setup) est introuvable : le dossier de l'application est construit, "
        "mais pas l'installeur, et rien n'est téléchargé. Installez Inno Setup 7 sur ce PC, "
        f"ou désignez son ISCC.exe par la variable {ENV_ISCC}, puis relancez le build. "
        f"Cherché dans la variable {ENV_ISCC}, puis :\n{looked}\n  puis le PATH. "
        "L'option --no-installer construit le dossier seul.")


def app_version(root: Path = ROOT) -> str:
    """``__version__`` of app/__init__.py, the one the spec reads too (``names.py``)."""
    try:
        return names.app_version(root)
    except ValueError as exc:
        raise BuildError(str(exc)) from None


def previous_installer(out: Path) -> str:
    """' ; <installer> reste celui d'un build précédent' when one is beside the folder, else ''.

    Said whenever this build writes no installer, so that an old version is not exported.
    """
    previous = out / INSTALLER
    return f" ; {previous} reste celui d'un build précédent" if previous.exists() else ""


def compile_installer(iscc: Path, dist: Path) -> Path:
    """Compile EditeurPDF.iss on ``dist`` into ``<parent of dist>/PurePDF-Setup_v<version>.exe``.

    ISCC writes into a staging folder; the installer and its manifest replace those of
    a previous build only once the compile has succeeded.
    """
    out = dist.parent
    staging = out / "build" / "installer"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    try:
        done = subprocess.run([str(iscc), "/Q", f"/O{staging}", f"/DSourceDir={dist}",
                               f"/DAppVersion={app_version()}", str(ISS)],
                              capture_output=True, cwd=str(PACKAGING))
        setup = staging / INSTALLER
        if done.returncode != 0 or not setup.is_file() or not (staging / MANIFEST).is_file():
            said = (done.stderr + done.stdout).decode("utf-8", "replace").strip()
            raise BuildError(f"la compilation de l'installeur a échoué (ISCC, code {done.returncode})"
                             f"{previous_installer(out)} : {said[-2000:]}")
        os.replace(staging / MANIFEST, out / MANIFEST)
        os.replace(setup, out / INSTALLER)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    installer = out / INSTALLER
    print(f"installer: {installer}", file=sys.stderr, flush=True)
    print(f"sha256 of {INSTALLER}: {sha256(installer)}", file=sys.stderr, flush=True)
    return installer


def _sign(exe: Path, thumbprint: str) -> None:
    try:
        found = sign.sign(exe, thumbprint)
    except sign.SigningError as exc:
        raise BuildError(f"signature de {exe.name} impossible : {exc}") from None
    print(f"signed by: {found['subject']} ({found['signer']})", flush=True)
    print(f"sha256 of {exe.name} signed: {sha256(exe)}", flush=True)
    print(f"signature read back: {found['status']}, chain {found['chain'] or 'OK'}", flush=True)
    if "UntrustedRoot" in found["chain"].split(","):
        # one language per line (18/B06): the facts above in English, the note to the human alone
        print("La chaîne finit sur une racine non approuvée sur ce PC : c'est attendu tant que "
              "le certificat n'y est pas installé (docs/installation.md).", flush=True)


def fingerprint(root: Path = ROOT) -> str:
    """SHA-256 of the relative paths and bytes of the files under app/, packaging/, requirements/.

    Compiled files and the dist/ and build/ folders are left out: the value only
    changes when the code the executable is built from changes.
    """
    digest = hashlib.sha256()
    for top in _SOURCES:
        base = root / top
        files = []
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in _SKIPPED_DIRS]
            files += [Path(dirpath) / f for f in filenames if not f.endswith((".pyc", ".pyo"))]
        for path in sorted(files, key=lambda p: p.relative_to(root).as_posix()):
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RefusedError(BuildError):
    """Windows refused to start the executable (Smart App Control)."""


def try_start(exe: Path) -> None:
    """Launch ``exe --serve 0`` without a window, wait for its address, stop it by its id.

    Raises RefusedError when Windows refuses the exe, BuildError when it does not start.
    """
    try:
        proc = subprocess.Popen([str(exe), "--serve", "0"], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                cwd=str(exe.parent), creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError as exc:
        if getattr(exc, "winerror", None) == BLOCKED_BY_POLICY:
            raise RefusedError(str(exc)) from exc
        raise
    line: list[bytes] = []
    try:
        reader = threading.Thread(target=lambda: line.append(proc.stdout.readline()), daemon=True)
        reader.start()
        reader.join(_START_TIMEOUT)
    finally:
        proc.kill()
        proc.wait(30)
        proc.stdout.close()
    if not (line and line[0].startswith(b"http://127.0.0.1:")):
        raise BuildError(f"{exe.name} construit ne démarre pas : il n'a pas donné son adresse "
                         f"en {_START_TIMEOUT} s (sortie : {line[:1]!r})")


def find_license(root: Path = ROOT) -> Path:
    """The text of the AGPL at the root of the repository, given with every form of the program."""
    path = root / LICENSE_FILE
    if not path.is_file() or b"GNU AFFERO GENERAL PUBLIC LICENSE" not in path.read_bytes():
        raise BuildError(f"{path} is absent or does not hold the text of the GNU AGPL: "
                         "the program is never delivered without its licence")
    return path


def is_tessdata(folder: Path | None) -> bool:
    return folder is not None and all((folder / n).is_file() for n in LANGUAGE_FILES)


def find_tessdata(option: str | None, env: str | None, start: Path = PACKAGING) -> Path:
    """The first valid tessdata folder: the option, the variable, then going up from ``start``."""
    candidates = [Path(v) for v in (option, env) if v]
    candidates += [folder / "tessdata" for folder in [start, *start.parents]]
    for folder in candidates:
        if is_tessdata(folder):
            return folder.resolve()
    raise BuildError(
        "no tessdata folder holding " + " and ".join(LANGUAGE_FILES) + " was found "
        f"(--tessdata, {ENV_TESSDATA}, then a 'tessdata' folder above {start}); "
        "the executable needs them for the OCR")


REFUSED_MESSAGE = (
    "Windows (Contrôle intelligent des applications) bloque {name} sur ce PC : l'exécutable "
    "construit ne sert que sur un autre PC. Sur ce PC, lancez l'application par le lanceur "
    "Python du dépôt, que pose packaging\\installer.ps1 (docs/guide.md, partie « Lancer "
    "l'application sur ce PC »).")


def _previous(folder: Path, patterns: tuple[str, ...]) -> list[Path]:
    """Files of ``folder`` named as a build of any version names them (``names.py``)."""
    if not folder.is_dir():
        return []
    return sorted({p for pattern in patterns for p in folder.glob(pattern) if p.is_file()})


def remove_stale_installers(out: Path) -> None:
    """Remove from ``out`` the installers of another version or unversioned (before 1.02).

    The installer of this version stays until a new compile replaces it.
    """
    for stale in _previous(out, names.INSTALLER_PATTERNS):
        if stale.name != INSTALLER:
            stale.unlink()
            print(f"removed the stale installer {stale}", file=sys.stderr, flush=True)


def print_final_paths(dist: Path, installer_built: bool = True) -> None:
    """The two files a build gives, on stderr (the output of the folder build stays as before).

    ``installer_built`` False: this build wrote no installer, the one beside is said to be old.
    """
    dist = dist.resolve()
    for label, path in (("exe", dist / EXE), ("installer", dist.parent / INSTALLER)):
        said = path if path.is_file() else f"{path} (absent)"
        if label == "installer" and path.is_file() and not installer_built:
            said = f"{path} (build précédent, pas celui de ce build)"
        print(f"final {label}: {said}", file=sys.stderr, flush=True)


def build(dist: Path, tessdata: Path) -> Path:
    dist = dist.resolve()
    if dist.exists() and any(dist.iterdir()) and not _previous(dist, names.EXE_PATTERNS):
        # Only a previous build is ever replaced, never another folder.
        raise BuildError(f"{dist} exists and holds no {NAME}_v*.exe nor {names.OLD_NAME}*.exe: "
                         "choose an empty or new folder")
    license_text = find_license()
    # The folder is replaced as a whole below (its exe of another version with it).
    remove_stale_installers(dist.parent)
    work = dist.parent / "build"
    staging = work / "dist"
    print(f"tessdata: {tessdata}", flush=True)
    env = {**os.environ, "SOURCE_DATE_EPOCH": BUILD_EPOCH}
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--distpath", str(staging), "--workpath", str(work),
                    str(PACKAGING / "EditeurPDF.spec")], check=True, cwd=str(ROOT), env=env)
    built = staging / NAME
    shutil.copytree(tessdata, built / "tessdata", dirs_exist_ok=True,
                    ignore=lambda _d, names: [n for n in names if n not in LANGUAGE_FILES])
    shutil.copyfile(license_text, built / LICENSE_FILE)
    if dist.exists():
        shutil.rmtree(dist)
    dist.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(built), str(dist))
    exe = dist / EXE
    print(f"built: {exe}", flush=True)
    print(f"sha256 of {exe.name}: {sha256(exe)}", flush=True)
    thumbprint = _signing.get()
    if thumbprint is None:
        print(f"{exe.name} n'est pas signé (aucun certificat, ou --unsigned : docs/installation.md)",
              flush=True)
    else:
        _sign(exe, thumbprint)
    compiler = _compiling.get()
    if isinstance(compiler, NoIsccError):
        raise NoIsccError(f"{compiler}{previous_installer(dist.parent)}")
    if compiler is None and previous_installer(dist.parent):
        print(f"installeur non construit{previous_installer(dist.parent)}", file=sys.stderr, flush=True)
    installer = compile_installer(compiler, dist) if compiler is not None else None
    try:
        try_start(exe)
    except RefusedError:
        message = REFUSED_MESSAGE.format(name=exe.name)
        if installer is not None:
            message += f" L'installeur est produit quand même, pour un autre PC : {installer}"
        raise RefusedError(message) from None
    print(f"{exe.name} started and was stopped: Windows lets it run", flush=True)
    # Last, so that a refused build is never taken for an up to date one.
    (dist / FINGERPRINT_FILE).write_text(fingerprint() + "\n", encoding="ascii")
    return dist


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Build {EXE} (one folder, no console).")
    parser.add_argument("--dist", help=f"folder of the executable (default {DEFAULT_DIST})")
    parser.add_argument("--tessdata", help="folder holding fra.traineddata and eng.traineddata")
    parser.add_argument("--unsigned", action="store_true",
                        help="do not sign the executable, even when the certificate exists")
    parser.add_argument("--no-installer", action="store_true",
                        help="build the folder only, "
                             f"without {INSTALLER} (no ISCC needed)")
    args = parser.parse_args(argv)
    try:
        tessdata = find_tessdata(args.tessdata, os.environ.get(ENV_TESSDATA))
        try:
            thumbprint = None if args.unsigned else sign.find_certificate()
        except sign.SigningError as exc:
            raise BuildError(str(exc)) from None
        compiler = None
        if not args.no_installer:
            try:
                compiler = find_iscc()
            except NoIsccError as exc:
                compiler = exc  # raised by build() once the folder is built (and signed)
        dist = Path(args.dist) if args.dist else DEFAULT_DIST
        with signing_with(thumbprint), compiling_with(compiler):
            build(dist, tessdata)
        print_final_paths(dist, installer_built=compiler is not None)
    except NoIsccError as exc:
        print(f"build failed: {exc}", file=sys.stderr)
        print_final_paths(dist, installer_built=False)
        return NO_ISCC_EXIT
    except RefusedError as exc:
        # The folder is built but not marked up to date (no fingerprint file).
        print(f"build failed: {exc}", file=sys.stderr)
        print_final_paths(dist, installer_built=compiler is not None)
        return REFUSED_EXIT
    except BuildError as exc:
        print(f"build failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
