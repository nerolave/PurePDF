"""Build the Mac kit (step 37) on this Windows PC, without a Mac.

Usage, with the Python of the project's ``.venv``::

    .venv\\Scripts\\python.exe packaging\\build_mac.py [--cache <folder>] [--out <folder>] [--offline]

A ``.app`` is built by PyInstaller on a Mac only, so the kit is the editor run by a
portable Python for macOS. It writes ``<out>/PurePDF-Mac_v<version>.zip`` (default
``versions/mac/`` at the root of the repository, ignored by git), its SHA256 in
``SHA256SUMS.txt`` beside it, and holds one folder ``PurePDF-Mac_v<version>/``:

* ``PurePDF.command``: opened by a double click; on the first launch it unpacks
  Python and installs the wheels with ``pip --no-index --no-deps`` inside the kit
  folder, then starts the editor; ``Relevé pour le développeur.command``: zips the
  logs, the macOS version, the processor and the filled test sheet, never a PDF;
* ``LISEZMOI.txt`` and ``Fiche d'essai.txt`` (``docs/essai_mac.md``) for the friend;
* ``LICENSE.txt``: the licence of PurePDF, without which no kit is built;
* ``support/``: ``app/`` (without ``__pycache__``), ``tessdata/`` (fra and eng, found
  as ``build.py`` finds them), ``lancer.py``, ``requirements.txt`` (``requirements/mac.txt``),
  ``wheels/`` and ``python/`` (the ``install_only`` archive of python-build-standalone).

Processors: ``ARCHES`` holds the Apple processor only. PyMuPDF 2.1, the version of the
Windows build, publishes no wheel for an Intel Mac (its last one is 1.28.2), and the
editor is not run on another engine than the one its tests prove. On an Intel Mac the
launcher says so and stops.

The network serves only this build, the first time (GitHub for Python, PyPI for the
wheels, checked by hash or by ``check_wheels``); the kit and the editor never use it.
The zip keeps the Unix modes (``external_attr``): the two ``.command`` are executable,
and every script gets LF line ends, which bash needs (git may check them out CRLF).
"""

from __future__ import annotations

import argparse
import base64
import email.parser
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import Version

PACKAGING = Path(__file__).resolve().parent
ROOT = PACKAGING.parent
MAC = PACKAGING / "mac"
sys.path.insert(0, str(PACKAGING))
import build  # noqa: E402  (packaging/build.py: find_tessdata)
import names  # noqa: E402  (packaging/names.py)

REQUIREMENTS = ROOT / "requirements" / "mac.txt"
PY = (3, 12)
MIN_MACOS = (13, 0)  # opencv-python-headless 5.0 for the Apple processor
PYTHON_RELEASE = "20261124"
PYTHON_VERSION = "3.12.16"
# processor (uname -m) -> (python-build-standalone triple, sha256 of its install_only archive)
ARCHES = {
    "arm64": ("aarch64-apple-darwin",
              "431b99a9c2cdd37ad9b06e425be0e520d2dbce0552abe454257abef592fe3634"),
}
# Published as sources only: its archive is downloaded from this address, checked by its hash, and
# its pure module packed here into a wheel (py3-none-any), without running its setup.py (B19).
SDIST_ONLY = {
    "proxy-tools": ("https://files.pythonhosted.org/packages/f2/cf/77d3e19b7fabd03895caca7857ef51e4c409e0ca6b37"
                    "ee6e9f7daa50b642/proxy_tools-0.1.0.tar.gz",
                    "ccb3751f529c047e2d8a58440d86b205303cf0fe8146f784d1cbcd94f0a28010"),
}
# Required by pymupdf 2.1 for its layout module only, which the editor never imports
# (tests/test_e37_kit.py imports the editor with them blocked).
NOT_SHIPPED = {"pymupdf4llm", "pymupdf-layout", "onnxruntime", "networkx", "pyyaml", "tabulate",
               "psutil", "flatbuffers", "protobuf", "packaging"}
KIT_FILES = {  # file of packaging/mac -> its place in the kit
    "PurePDF.command": "PurePDF.command",
    "Relevé pour le développeur.command": "Relevé pour le développeur.command",
    "LISEZMOI.txt": "LISEZMOI.txt",
    "lancer.py": "support/lancer.py",
}
EXECUTABLE = (".command",)
LF_SUFFIXES = {".command", ".py", ".txt", ".md", ".js", ".html", ".css", ".json"}
STORED = {".whl", ".gz", ".traineddata", ".png", ".jpg", ".ico", ".woff2"}


class KitError(Exception):
    pass


def kit_stem(root: Path = ROOT) -> str:
    return f"{names.NAME}-Mac_v{names.app_version(root)}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def python_archive(arch: str) -> str:
    return f"cpython-{PYTHON_VERSION}+{PYTHON_RELEASE}-{ARCHES[arch][0]}-install_only.tar.gz"


def fetch_python(cache: Path, arch: str, offline: bool = False) -> Path:
    """The portable Python of ``arch``, downloaded once and checked by its hash."""
    folder = cache / "python"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / python_archive(arch)
    expected = ARCHES[arch][1]
    if target.is_file() and sha256(target) == expected:
        return target
    if offline:
        raise KitError(f"{target} is missing or altered, and --offline forbids the download")
    url = ("https://github.com/astral-sh/python-build-standalone/releases/download/"
           f"{PYTHON_RELEASE}/{python_archive(arch).replace('+', '%2B')}")
    print(f"download {url}", file=sys.stderr)
    partial = target.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=300) as response, partial.open("wb") as out:
        shutil.copyfileobj(response, out)
    found = sha256(partial)
    if found != expected:
        partial.unlink()
        raise KitError(f"hash mismatch for {target.name}: {found}")
    partial.replace(target)
    return target


def read_requirements(path: Path = REQUIREMENTS) -> dict[str, Version]:
    """``{canonical name: pinned version}`` of a file of ``name==version`` lines."""
    pins: dict[str, Version] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        req = Requirement(line)
        spec = list(req.specifier)
        if len(spec) != 1 or spec[0].operator != "==" or req.marker is not None:
            raise KitError(f"not pinned by == without marker: {line}")
        pins[canonicalize_name(req.name)] = Version(spec[0].version)
    return pins


def platforms(arch: str) -> list[str]:
    major, minor = MIN_MACOS
    return [f"macosx_{major}_{minor}_{arch}", f"macosx_{major}_{minor}_universal2"]


def fetch_wheels(cache: Path, offline: bool = False) -> Path:
    """The wheels of ``requirements/mac.txt`` for every processor of ``ARCHES``, in one folder."""
    folder = cache / "wheels"
    folder.mkdir(parents=True, exist_ok=True)
    pins = read_requirements()
    if offline:
        return folder
    binary = folder / "binaires.txt"
    binary.write_text("".join(f"{n}=={v}\n" for n, v in pins.items() if n not in SDIST_ONLY),
                      encoding="utf-8")
    for arch in ARCHES:
        options = [o for p in platforms(arch) for o in ("--platform", p)]
        subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps", "--only-binary=:all:",
                        "--python-version", "%d.%d" % PY, "--implementation", "cp", *options,
                        "--disable-pip-version-check", "-d", str(folder), "-r", str(binary)], check=True)
    for name in sorted(set(SDIST_ONLY) & set(pins)):
        pure_wheel(name, pins[name], folder)
    binary.unlink()
    return folder


def pure_wheel(name: str, version: Version, folder: Path) -> Path:
    """The wheel of a pure package published as sources only (``SDIST_ONLY``): its archive is
    downloaded and checked by its hash, then its package folder is packed with the metadata of
    the archive (PKG-INFO). Nothing of the archive runs (no setup.py, no pip build)."""
    url, expected = SDIST_ONLY[name]
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    found = hashlib.sha256(data).hexdigest()
    if found != expected:
        raise KitError(f"hash mismatch for the sources of {name}: {found}")
    module = name.replace("-", "_")
    dist = f"{module}-{version}"
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar.getmembers():
            parts = member.name.split("/")
            if member.isfile() and len(parts) >= 3 and parts[1] == module and parts[-1].endswith(".py"):
                files["/".join(parts[1:])] = tar.extractfile(member).read()
            elif member.isfile() and parts[1:] == ["PKG-INFO"]:
                files[f"{dist}.dist-info/METADATA"] = tar.extractfile(member).read()
    if not any(f.startswith(module + "/") for f in files) or f"{dist}.dist-info/METADATA" not in files:
        raise KitError(f"the sources of {name} hold no package {module}/ or no PKG-INFO")
    files[f"{dist}.dist-info/WHEEL"] = (b"Wheel-Version: 1.0\nGenerator: build_mac\nRoot-Is-Purelib: true\n"
                                        b"Tag: py3-none-any\n")
    files[f"{dist}.dist-info/top_level.txt"] = (module + "\n").encode()
    record = "".join(
        "%s,sha256=%s,%d\n" % (n, base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b"=").decode(), len(b))
        for n, b in files.items())
    files[f"{dist}.dist-info/RECORD"] = (record + f"{dist}.dist-info/RECORD,,\n").encode()
    target = folder / f"{dist}-py3-none-any.whl"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)
    return target


def _mac_version(platform_tag: str, arch: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"macosx_(\d+)_(\d+)_(\w+)", platform_tag)
    if not m or m.group(3) not in (arch, "universal2"):
        return None
    return int(m.group(1)), int(m.group(2))


def mac_compatible(filename: str, arch: str) -> bool:
    """True when the wheel installs on CPython ``PY`` of macOS ``MIN_MACOS`` for ``arch``."""
    _name, _version, _build, tags = parse_wheel_filename(filename)
    for tag in tags:
        interp, abi = tag.interpreter, tag.abi
        if interp.startswith("py"):
            ok_python = interp in ("py3", "py2.py3") or interp == "py%d%d" % PY
        elif interp.startswith("cp"):
            n = int(interp[2:3]), int(interp[3:])
            ok_python = (abi == "abi3" and n <= PY) or (n == PY and abi == "cp%d%d" % PY)
        else:
            ok_python = False
        if tag.platform == "any":
            ok_platform = True
        else:
            v = _mac_version(tag.platform, arch)
            ok_platform = v is not None and v <= MIN_MACOS
        if ok_python and ok_platform:
            return True
    return False


def _metadata(wheel: Path):
    with zipfile.ZipFile(wheel) as z:
        meta = next(n for n in z.namelist() if re.fullmatch(r"[^/]+\.dist-info/METADATA", n))
        return email.parser.Parser().parsestr(z.read(meta).decode("utf-8"))


def mac_environment(arch: str) -> dict[str, str]:
    """The marker environment of CPython ``PY`` on macOS for ``arch``."""
    return {"sys_platform": "darwin", "platform_system": "Darwin", "os_name": "posix",
            "platform_machine": arch, "implementation_name": "cpython",
            "platform_python_implementation": "CPython", "python_version": "%d.%d" % PY,
            "python_full_version": PYTHON_VERSION, "implementation_version": PYTHON_VERSION,
            "platform_release": "", "platform_version": "", "extra": ""}


def check_wheels(folder: Path, arch: str, pins: dict[str, Version] | None = None) -> list[str]:
    """What keeps the wheels of ``folder`` from installing offline on a Mac of ``arch``:
    a pinned package without a compatible wheel of its version, or a dependency (its
    markers read for macOS) neither pinned at a version it accepts nor in ``NOT_SHIPPED``.
    Empty when ``pip install --no-index --no-deps`` gets the whole editor."""
    pins = read_requirements() if pins is None else pins
    env = mac_environment(arch)
    chosen: dict[str, Path] = {}
    for wheel in sorted(folder.glob("*.whl")):
        name, version, _b, _t = parse_wheel_filename(wheel.name)
        if pins.get(name) == version and mac_compatible(wheel.name, arch):
            chosen[name] = wheel
    problems = [f"{arch}: no wheel of {n}=={v} for macOS {MIN_MACOS[0]}" for n, v in pins.items()
                if n not in chosen]
    for name, wheel in chosen.items():
        for line in _metadata(wheel).get_all("Requires-Dist") or []:
            req = Requirement(line)
            if req.marker is not None and not req.marker.evaluate(env):
                continue
            dep = canonicalize_name(req.name)
            if dep in NOT_SHIPPED and dep not in pins:
                continue
            if dep not in pins:
                problems.append(f"{arch}: {name} requires {req}, not in {REQUIREMENTS.name}")
            elif not req.specifier.contains(pins[dep], prereleases=True):
                problems.append(f"{arch}: {name} requires {req}, pinned {pins[dep]}")
    return problems


def _write(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    data = source.read_bytes()
    if source.suffix.lower() in LF_SUFFIXES:
        data = data.replace(b"\r\n", b"\n")
    target.write_bytes(data)


def assemble(kit: Path, wheels: Path, pythons: list[Path], tessdata: Path) -> None:
    """Lay the kit out in ``kit`` (emptied first)."""
    if kit.exists():
        shutil.rmtree(kit)
    for source, place in KIT_FILES.items():
        _write(MAC / source, kit / place)
    _write(ROOT / "docs" / "essai_mac.md", kit / "Fiche d'essai.txt")
    _write(build.find_license(ROOT), kit / build.LICENSE_FILE)
    support = kit / "support"
    for path in sorted((ROOT / "app").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            _write(path, support / path.relative_to(ROOT))
    for n in build.LANGUAGE_FILES:
        _write(tessdata / n, support / "tessdata" / n)
    _write(REQUIREMENTS, support / "requirements.txt")
    pins = read_requirements()
    for wheel in sorted(wheels.glob("*.whl")):
        name, version, _b, _t = parse_wheel_filename(wheel.name)
        if pins.get(name) == version and any(mac_compatible(wheel.name, a) for a in ARCHES):
            _write(wheel, support / "wheels" / wheel.name)
    for archive in pythons:
        _write(archive, support / "python" / archive.name)
    (support / "version.txt").write_bytes((names.app_version() + "\n").encode("ascii"))  # LF (B08)
    # The update erases these files of a former version, and keeps any other one, put by the user.
    listed = sorted({p.relative_to(kit).as_posix() for p in kit.rglob("*") if p.is_file()} | {"support/fichiers.txt"})
    (support / "fichiers.txt").write_bytes(("\n".join(listed) + "\n").encode("utf-8"))


def unix_mode(relative: str) -> int:
    return 0o100755 if relative.endswith(EXECUTABLE) else 0o100644


def write_zip(kit: Path, target: Path) -> None:
    """Zip ``kit`` into ``target`` as a Unix archive: each entry carries its mode in
    ``external_attr`` (the ``.command`` executable), as the Archive Utility of macOS reads it."""
    partial = target.with_name(target.name + ".part")
    stamp = time.localtime()[:6]
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in [kit, *sorted(kit.rglob("*"))]:
            relative = path.relative_to(kit.parent).as_posix()
            if path.is_dir():
                info = zipfile.ZipInfo(relative + "/", stamp)
                info.create_system = 3
                info.external_attr = (0o40755 << 16) | 0x10
                z.writestr(info, b"")
                continue
            info = zipfile.ZipInfo(relative, stamp)
            info.create_system = 3
            info.external_attr = unix_mode(relative) << 16
            info.compress_type = zipfile.ZIP_STORED if path.suffix in STORED else zipfile.ZIP_DEFLATED
            with path.open("rb") as src, z.open(info, "w", force_zip64=True) as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
    partial.replace(target)


def write_sums(folder: Path) -> Path:
    sums = folder / "SHA256SUMS.txt"
    kits = [p for name in (names.NAME, names.OLD_NAME) for p in folder.glob(f"{name}-Mac_v*.zip")]
    lines = [f"{sha256(p)}  {p.name}\n" for p in sorted(kits)]
    sums.write_text("".join(lines), encoding="utf-8", newline="\n")
    return sums


def build_kit(cache: Path, out: Path, tessdata: Path, offline: bool = False) -> Path:
    pythons = [fetch_python(cache, arch, offline) for arch in ARCHES]
    wheels = fetch_wheels(cache, offline)
    problems = [p for arch in ARCHES for p in check_wheels(wheels, arch)]
    if problems:
        raise KitError("the wheels do not install offline:\n  " + "\n  ".join(problems))
    stem = kit_stem()
    staging = cache / "kit"
    assemble(staging / stem, wheels, pythons, tessdata)
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{stem}.zip"
    write_zip(staging / stem, target)
    shutil.rmtree(staging)
    write_sums(out)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the Mac kit of the editor (step 37).")
    parser.add_argument("--cache", default=str(ROOT / "tmp" / "mac-cache"),
                        help="downloads kept between builds (default tmp/mac-cache)")
    parser.add_argument("--out", default=str(ROOT / "versions" / "mac"),
                        help="folder of the kit (default versions/mac)")
    parser.add_argument("--tessdata", default=None)
    parser.add_argument("--offline", action="store_true", help="use the cache only, no download")
    args = parser.parse_args(argv)
    try:
        tessdata = build.find_tessdata(args.tessdata, os.environ.get(build.ENV_TESSDATA))
        target = build_kit(Path(args.cache), Path(args.out), tessdata, args.offline)
    except (KitError, build.BuildError, subprocess.CalledProcessError) as exc:
        print(f"build_mac: {exc}", file=sys.stderr)
        return 1
    print(f"{target}\nsha256 {sha256(target)}\nsize {target.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
