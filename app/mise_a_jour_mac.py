"""The update of the Mac kit: where the kit is, and a new kit unpacked beside the one in place.

``app.mise_a_jour`` reads, checks and downloads (``latest-mac.json``, signed by the same key as
``latest.json``). A kit has no installer, so the two halves of the installation are here and in
``PurePDF.command``:

1. ``PurePDF.command``, once the editor ended without an error, runs ``lancer.py
   --poser-mise-a-jour``, that is ``mise_a_jour.install_after_closing``: every check again, then
   ``stage`` below unpacks the zip into ``mise-a-jour/nouveau`` of the kit and writes
   ``mise-a-jour/pret`` last. Cmd+Q ends the process of a Mac without going back to
   ``app/window.py``: the command of the kit sees every end, the window does not.
2. ``PurePDF.command`` puts ``support`` and its own files in their place, keeps the version before
   until the new one has run, and starts again in the same Terminal window.

Nothing of the kit in use is touched here. Standard library only.
"""

from __future__ import annotations

import hashlib
import io
import os
import shutil
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath

COMMAND = "PurePDF.command"
PLACE = "mise-a-jour"          # folder of the kit, read by PurePDF.command
NEW = "nouveau"
READY = "pret"
BEGUN = "en-preparation"       # the version being unpacked, until it is ready
FILES = "support/fichiers.txt"  # every file of the kit: any other one is the user's, and is kept
NEEDED = (COMMAND, FILES, "support/lancer.py", "support/version.txt", "support/requirements.txt",
          "support/app/__init__.py", "support/app/__main__.py")
MARGIN = 1024 ** 3             # bytes left free beside the new kit: its Python and its packages
MAX_FILES = 20_000


class KitError(Exception):
    """The new kit is refused: nothing is staged, the version in place stays."""


def kit_folder() -> Path | None:
    """The folder of the Mac kit this code runs from, or None (Windows, repository, other copy)."""
    if sys.platform != "darwin" or getattr(sys, "frozen", False):
        return None
    support = Path(__file__).resolve().parent.parent
    kit = support.parent
    if support.name != "support" or not (support / "lancer.py").is_file() \
            or not (support / "version.txt").is_file() or not (kit / COMMAND).is_file():
        return None
    return kit


def writable(kit: Path) -> bool:
    """Whether the update can be put in ``kit``: its files are replaced by the user who runs it."""
    return os.access(kit, os.W_OK) and os.access(kit / "support", os.W_OK)


def waiting() -> str | None:
    """The version unpacked in the kit, or being unpacked, that waits to be put in place, or None."""
    kit = kit_folder()
    for name in (READY, BEGUN) if kit else ():
        try:
            return (kit / PLACE / name).read_text(encoding="ascii").strip()
        except (OSError, ValueError):
            continue
    return None


def _members(archive: zipfile.ZipFile, version: str) -> list[tuple[zipfile.ZipInfo, str]]:
    """The files of the zip with their path in the kit; refused when one would leave it."""
    root = f"PurePDF-Mac_v{version}"
    infos = archive.infolist()
    if len(infos) > MAX_FILES:
        raise KitError("too many files")
    found, seen = [], set()
    for info in infos:
        name = info.filename
        parts = PurePosixPath(name).parts
        if name.startswith("/") or "\\" in name or ":" in name or ".." in parts or not parts or parts[0] != root:
            raise KitError("a file outside the kit")
        kind = stat.S_IFMT(info.external_attr >> 16)
        if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise KitError("a link or a special file")
        if info.is_dir():
            continue
        relative = "/".join(parts[1:])
        if not relative or relative.casefold() in seen:
            raise KitError("a file named twice")
        seen.add(relative.casefold())
        found.append((info, relative))
    names = {relative for _, relative in found}
    missing = [n for n in NEEDED if n not in names]
    if missing or not any(n.startswith("support/python/") and n.endswith(".tar.gz") for n in names):
        raise KitError("not a whole kit")
    return found


def stage(path: Path, version: str, kit: Path | None = None, sha256: str | None = None) -> Path:
    """Unpack the kit ``path`` into ``mise-a-jour/nouveau`` of the kit in use. The zip is read once
    (200 MB): the bytes unpacked are the ones ``sha256`` was checked on, whatever the file becomes.

    ``mise-a-jour/pret`` is written last, so a stop in the middle leaves nothing to install."""
    kit = kit or kit_folder()
    if kit is None:
        raise KitError("not run from a kit")
    place = kit / PLACE
    if any((place / name).exists() for name in ("en-cours", "precedent", "refuse")):
        raise KitError("the update before is not over")   # its former version is still kept there
    if place.exists():
        shutil.rmtree(place)
    new = place / NEW
    try:
        place.mkdir()
        (place / BEGUN).write_bytes((version + "\n").encode("ascii"))
        data = path.read_bytes()
        if sha256 is not None and hashlib.sha256(data).hexdigest() != sha256.lower():
            raise KitError("not the file that was checked")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = _members(archive, version)
            if shutil.disk_usage(kit).free < sum(i.file_size for i, _ in members) + MARGIN:
                raise KitError("not enough room on the disk")
            for info, relative in members:
                target = new / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, open(target, "wb") as out:   # its CRC is checked
                    shutil.copyfileobj(source, out, 1024 * 1024)
                os.chmod(target, 0o755 if relative.endswith(".command") else 0o644)
        if (new / "support" / "version.txt").read_text(encoding="ascii").strip() != version:
            raise KitError("another version than announced")
        if hasattr(os, "sync"):
            os.sync()   # the files reach the disk before what says they are ready
        partial = place / (READY + ".part")
        partial.write_bytes((version + "\n").encode("ascii"))
        os.replace(partial, place / READY)
        (place / BEGUN).unlink()
    except (OSError, ValueError, MemoryError, zipfile.BadZipFile, KitError) as error:
        shutil.rmtree(place, ignore_errors=True)
        raise error if isinstance(error, KitError) else KitError(type(error).__name__) from error
    return new


def stage_and_say(path: Path, version: str, sha256: str) -> Path:
    """``stage``, a refusal said in the Terminal window of the kit (and so in its log)."""
    try:
        return stage(path, version, sha256=sha256)
    except KitError as error:
        print(f"La mise à jour n'a pas pu être préparée ({error}) : votre version reste en place.", flush=True)
        raise
