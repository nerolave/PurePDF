"""Keep every released version of the three deliverables, one folder each.

Usage, with the Python of the project's ``.venv``, once ``build.py`` and
``build_client.py`` have run for the version of ``app/__init__.py``::

    .venv\\Scripts\\python.exe packaging\\archive_versions.py [--dist <folder>] [--dossier <folder>]

It copies from ``<dist>`` (default ``packaging/dist``) into ``<dossier>`` (default
``versions/`` at the root of the repository, ignored by git):

| Folder        | File                              | From                                   |
| ------------- | --------------------------------- | -------------------------------------- |
| executable/   | PurePDF_v<version>.zip         | the folder ``PurePDF/`` (portable)  |
| installeur/   | PurePDF-Setup_v<version>.exe   | the Inno Setup installer               |
| python/       | PurePDF-Python_v<version>.zip  | the client kit of ``build_client.py``  |

The exe alone does not run without its ``_internal`` folder, hence the zip of the
whole folder. A version already archived is never replaced (``--remplacer`` to do
it); each file is written beside its target then moved in place, and every folder
gets ``SHA256SUMS.txt`` listing all its versions. Nothing else is touched.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

PACKAGING = Path(__file__).resolve().parent
ROOT = PACKAGING.parent
sys.path.insert(0, str(PACKAGING))
import names  # noqa: E402  (packaging/names.py)

FOLDERS = ("executable", "installeur", "python")


class ArchiveError(Exception):
    pass


def sources(dist: Path, root: Path = ROOT) -> dict[str, Path]:
    """The three deliverables of this version in ``dist``; ArchiveError names the missing."""
    found = {
        "executable": dist / names.NAME,
        "installeur": dist / names.installer_name(root),
        "python": dist / f"{names.client_stem(root)}.zip",
    }
    missing = []
    if not (found["executable"] / names.exe_name(root)).is_file():
        missing.append(f"{found['executable'] / names.exe_name(root)} (packaging/build.py)")
    if not found["installeur"].is_file():
        missing.append(f"{found['installeur']} (packaging/build.py, Inno Setup)")
    if not found["python"].is_file():
        missing.append(f"{found['python']} (packaging/build_client.py)")
    if missing:
        raise ArchiveError("missing for version " + names.app_version(root) + ": "
                           + "; ".join(missing))
    return found


def targets(archive: Path, root: Path = ROOT) -> dict[str, Path]:
    return {
        "executable": archive / "executable" / f"{names.exe_stem(root)}.zip",
        "installeur": archive / "installeur" / names.installer_name(root),
        "python": archive / "python" / f"{names.client_stem(root)}.zip",
    }


def zip_folder(folder: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as out:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                out.write(path, Path(folder.name) / path.relative_to(folder))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_sums(folder: Path) -> None:
    lines = [f"{sha256(p)}  {p.name}\n" for p in sorted(folder.iterdir())
             if p.is_file() and p.name != "SHA256SUMS.txt" and not p.name.endswith(".part")]
    (folder / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf-8")


def archive(dist: Path, dossier: Path, replace: bool = False, root: Path = ROOT) -> list[str]:
    """Copy the deliverables of this version; returns one French line per folder."""
    src, dst = sources(dist, root), targets(dossier, root)
    report = []
    for key in FOLDERS:
        target = dst[key]
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and not replace:
            report.append(f"{key} : {target.name} déjà archivé, gardé tel quel")
            continue
        partial = target.parent / f"{target.name}.part"
        if src[key].is_dir():
            zip_folder(src[key], partial)
        else:
            shutil.copy2(src[key], partial)
        partial.replace(target)
        write_sums(target.parent)
        report.append(f"{key} : {target}")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist", type=Path, default=PACKAGING / "dist")
    parser.add_argument("--dossier", type=Path, default=ROOT / "versions")
    parser.add_argument("--remplacer", action="store_true",
                        help="replace a version already archived")
    args = parser.parse_args(argv)
    try:
        for line in archive(args.dist.resolve(), args.dossier.resolve(), args.remplacer):
            print(line)
    except ArchiveError as exc:
        print(f"archive_versions: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
