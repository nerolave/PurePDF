"""Start the editor from the Mac kit (step 37), run by ``PurePDF.command``.

The command has put the portable Python in ``support/runtime/<processor>/`` and installed the
packages into it (no ``PYTHONPATH``, which a « : » in the name of a folder would cut, B20).
This file puts ``support`` first on the path, and sets what the editor reads from the
environment of Windows to its macOS place:

* ``APPDATA``: the preferences go to ``~/Library/Application Support/EditeurPDF/``, the one
  thing the kit leaves outside its folder (step 37, recipe point 6);
* the working folder is ``support/``, so ``tessdata/`` sits beside ``app/``.

``--poser-mise-a-jour``, given by ``PurePDF.command`` once the editor ended: no window, the update
asked in « À propos » is checked again and unpacked (``app/mise_a_jour_mac.py``).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SUPPORT = Path(__file__).resolve().parent


def prepare(env: dict | None = None, home: Path | None = None) -> None:
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    env.setdefault("APPDATA", str(home / "Library" / "Application Support"))
    if str(SUPPORT) not in sys.path:
        sys.path.insert(0, str(SUPPORT))
    # A relative path given to the command names a file of the folder it was given in.
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        sys.argv[1] = os.path.abspath(sys.argv[1])
    os.chdir(SUPPORT)


def main() -> None:
    prepare()
    if sys.argv[1:] == ["--poser-mise-a-jour"]:
        from app.mise_a_jour import install_after_closing

        install_after_closing()
        return
    from app.__main__ import main as app_main

    app_main()


if __name__ == "__main__":
    main()
