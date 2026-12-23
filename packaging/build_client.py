"""Build the client kit: the editor run by a signed Python, for a PC where Smart App
Control blocks the self signed ``PurePDF_v<version>.exe`` (measured 2026-11-17).

Usage, with the Python of the project's ``.venv``::

    .venv\\Scripts\\python.exe packaging\\build_client.py [--dist <folder>] [--no-zip]

It writes ``<dist>/PurePDF-Python_v<version>/`` (default ``packaging/dist``, ignored
by git) and its zip beside it, holding:

* ``python/``: Python ``PYTHON_VERSION`` for Windows x64, the ``tools`` folder of the
  official NuGet package ``python`` (python.exe, pythonw.exe and the standard library,
  all signed by the Python Software Foundation, pip included). The package is
  downloaded once into ``<dist>/cache-client`` and checked against ``PYTHON_SHA256``;
* ``roues/``: the wheels of the packages the editor imports, at the versions pinned
  in ``requirements/`` (``pip wheel -c``), and ``requirements.txt`` listing them;
* ``app/`` (without ``__pycache__``) and ``tessdata/`` (fra and eng, found as
  ``build.py`` finds them: ``--tessdata``, ``EDITEUR_PDF_TESSDATA``, then going up);
* ``installer.cmd``, ``desinstaller.cmd``, ``diagnostic.py``, ``LISEZMOI.txt`` of
  ``packaging/client/``, ``LICENSE.txt`` (the licence of PurePDF) and ``version.txt``.

The build needs the network (NuGet, PyPI) the first time; the kit never does: the
client runs ``installer.cmd``, which installs with ``pip --no-index``. The scripts and
texts get CRLF line ends, which cmd needs for its labels.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

PACKAGING = Path(__file__).resolve().parent
ROOT = PACKAGING.parent
sys.path.insert(0, str(PACKAGING))
import build  # noqa: E402  (packaging/build.py: find_tessdata)
import names  # noqa: E402  (packaging/names.py)

PYTHON_VERSION = "3.12.10"
PYTHON_URL = f"https://www.nuget.org/api/v2/package/python/{PYTHON_VERSION}"
PYTHON_SHA256 = "0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8"
# What app/ imports (the rest comes as their dependencies), see the spec's EXCLUDED.
RUNTIME = ["fastapi", "uvicorn", "python-multipart", "pydantic", "pywebview", "pymupdf",
           "pdf2docx", "numpy", "cryptography"]
CLIENT_FILES = ["installer.cmd", "desinstaller.cmd", "diagnostic.py", "LISEZMOI.txt"]
CRLF_SUFFIXES = {".cmd", ".txt"}


def fetch_python(cache: Path) -> Path:
    """The NuGet package of Python, downloaded once and checked by its hash."""
    cache.mkdir(parents=True, exist_ok=True)
    package = cache / f"python.{PYTHON_VERSION}.nupkg"
    if not package.is_file() or sha256(package) != PYTHON_SHA256:
        print(f"download {PYTHON_URL}", file=sys.stderr)
        partial = package.with_suffix(".part")
        with urllib.request.urlopen(PYTHON_URL, timeout=120) as response, partial.open("wb") as out:
            shutil.copyfileobj(response, out)
        found = sha256(partial)
        if found != PYTHON_SHA256:
            partial.unlink()
            raise SystemExit(f"python package hash mismatch: {found}")
        partial.replace(package)
    return package


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def build_wheels(cache: Path) -> Path:
    """Wheels of RUNTIME and their dependencies, pinned by requirements/*.txt."""
    wheels = cache / "roues"
    # Fresh each build: wheels of an older pin would sit beside the new ones
    # (pip's own cache keeps the downloads).
    shutil.rmtree(wheels, ignore_errors=True)
    wheels.mkdir(parents=True)
    constraints = cache / "contraintes.txt"
    constraints.write_text("".join((p.read_text(encoding="utf-8").rstrip() + "\n")
                                   for p in sorted((ROOT / "requirements").glob("*.txt"))),
                           encoding="utf-8")
    subprocess.run([sys.executable, "-m", "pip", "wheel", "-q", "--disable-pip-version-check",
                    "-w", str(wheels), "-c", str(constraints), *RUNTIME], check=True)
    return wheels


def requirements_of(wheels: Path) -> str:
    """``name==version`` of every wheel of the folder, one per line, sorted."""
    pins = set()
    for wheel in wheels.glob("*.whl"):
        name, version = wheel.name.split("-")[:2]
        pins.add(f"{name}=={version}")
    return "".join(f"{pin}\n" for pin in sorted(pins, key=str.lower))


def copy_crlf(source: Path, target: Path) -> None:
    data = source.read_bytes()
    if source.suffix.lower() in CRLF_SUFFIXES:
        data = re.sub(rb"\r?\n", b"\r\n", data)
    target.write_bytes(data)


def assemble(kit: Path, package: Path, wheels: Path, tessdata: Path, root: Path = ROOT) -> None:
    """Fill the empty folder ``kit`` (see the module docstring)."""
    with zipfile.ZipFile(package) as nupkg:
        members = [m for m in nupkg.namelist() if m.startswith("tools/") and not m.endswith("/")]
        for member in members:
            target = kit / "python" / member[len("tools/"):]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(nupkg.read(member))
    if not (kit / "python" / "pythonw.exe").is_file():
        raise SystemExit("pythonw.exe missing from the python package")
    shutil.copytree(wheels, kit / "roues")
    (kit / "requirements.txt").write_text(requirements_of(wheels), encoding="utf-8")
    shutil.copytree(root / "app", kit / "app", ignore=shutil.ignore_patterns("__pycache__"))
    (kit / "tessdata").mkdir()
    for name in build.LANGUAGE_FILES:
        shutil.copy2(tessdata / name, kit / "tessdata" / name)
    for name in CLIENT_FILES:
        copy_crlf(root / "packaging" / "client" / name, kit / name)
    copy_crlf(build.find_license(root), kit / build.LICENSE_FILE)
    (kit / "version.txt").write_bytes(names.app_version(root).encode("ascii") + b"\r\n")


def write_zip(kit: Path) -> Path:
    # Not with_suffix: "PurePDF-Python_v1.02" would lose its ".02".
    archive = kit.parent / f"{kit.name}.zip"
    partial = kit.parent / f"{kit.name}.zip.part"
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as out:
        for path in sorted(kit.rglob("*")):
            if path.is_file():
                out.write(path, Path(kit.name) / path.relative_to(kit))
    partial.replace(archive)
    return archive


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist", type=Path, default=PACKAGING / "dist")
    parser.add_argument("--tessdata", help="folder holding fra and eng.traineddata")
    parser.add_argument("--no-zip", action="store_true")
    args = parser.parse_args(argv)
    dist = args.dist.resolve()
    cache = dist / "cache-client"
    build.find_license()  # refused before the previous kit is removed
    for old in [p for name in (names.NAME, names.OLD_NAME) for p in dist.glob(f"{name}-Python_v*")]:
        if old.is_dir():
            shutil.rmtree(old)
        elif old.is_file():
            old.unlink()
    tessdata = build.find_tessdata(args.tessdata, os.environ.get(build.ENV_TESSDATA))
    package = fetch_python(cache)
    wheels = build_wheels(cache)
    kit = dist / names.client_stem()
    kit.mkdir(parents=True)
    assemble(kit, package, wheels, tessdata)
    print(f"final kit folder: {kit}", file=sys.stderr)
    if not args.no_zip:
        print(f"final kit zip: {write_zip(kit)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
