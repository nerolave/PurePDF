"""Names of the built files, carrying the version of app/__init__.py.

The single source of the version is ``__version__`` of ``app/__init__.py``; it is
read as text, never imported, so that the spec (run by PyInstaller), ``build.py``
and the tests all see the version of the tree they belong to. With
``__version__ = "1.02"``:

* ``exe_name()``       PurePDF_v1.02.exe, inside the folder ``PurePDF``;
* ``pkg_name()``       PurePDF_v1.02.pkg, the code beside it (PyInstaller names
  the archive after the exe, append_pkg=False);
* ``installer_name()`` PurePDF-Setup_v1.02.exe, beside the folder.

``packaging/EditeurPDF.iss`` builds the same names from the AppVersion that
``build.py`` passes to ISCC.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "PurePDF"
OLD_NAME = "EditeurPDF"  # up to 1.41 (step 75)
# Every name a build of this tree or of an older one may have left: unversioned
# (before 1.02), of another version, or under the former name.
EXE_PATTERNS = (f"{NAME}_v*.exe", f"{OLD_NAME}.exe", f"{OLD_NAME}_v*.exe")
INSTALLER_PATTERNS = (f"{NAME}-Setup_v*.exe", f"{OLD_NAME}-Setup.exe", f"{OLD_NAME}-Setup_v*.exe")


def app_version(root: Path = ROOT) -> str:
    """``__version__`` of ``<root>/app/__init__.py``; ValueError when there is none."""
    found = re.search(r'__version__\s*=\s*"([^"]+)"',
                      (root / "app" / "__init__.py").read_text(encoding="utf-8"))
    if not found:
        raise ValueError("no __version__ in app/__init__.py")
    return found.group(1)


def exe_stem(root: Path = ROOT) -> str:
    return f"{NAME}_v{app_version(root)}"


def exe_name(root: Path = ROOT) -> str:
    return exe_stem(root) + ".exe"


def pkg_name(root: Path = ROOT) -> str:
    return exe_stem(root) + ".pkg"


def installer_name(root: Path = ROOT) -> str:
    return f"{NAME}-Setup_v{app_version(root)}.exe"


def client_stem(root: Path = ROOT) -> str:
    """PurePDF-Python_v1.02: folder and zip of the client kit (``build_client.py``),
    which runs the editor by a signed Python instead of the exe."""
    return f"{NAME}-Python_v{app_version(root)}"
