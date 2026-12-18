"""Entry of the editor started by a path, whatever the working folder.

* ``pythonw.exe packaging\\launcher.py [file.pdf]``: the command of the "Open with"
  entry posed by ``installer.ps1``. Windows starts it in a folder of its own choice
  (the registry cannot fix one), so the root of the repository is put first in
  ``sys.path`` and made the working folder before ``app`` is imported; a relative
  argument is made absolute first, against the folder it was given in.
* frozen by PyInstaller into ``PurePDF_v<version>.exe`` (see ``EditeurPDF.spec``): ``app``
  is in the bundle, nothing is changed.
"""

import os
import sys


def _prepare() -> None:
    if getattr(sys, "frozen", False):
        return
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # Every argument of app.__main__ that names a file is made absolute against the folder it was
    # given in, before the move to the root: the PDF to open, and each file of ``--assembler`` and
    # ``--cherchable`` (step 57, 54/B04). A name that starts with a dash is a file when such a file
    # is there, else it stays as typed, for parse() to refuse as an unknown option.
    # ``--serve <port>`` is left.
    args = sys.argv[1:]
    if args and args[0] in ("--assembler", "--cherchable"):
        named = range(2, len(sys.argv))
    elif args and args[0] != "--serve":
        named = range(1, 2)
    else:
        named = range(0)
    for i in named:
        item = sys.argv[i]
        if item and (not item.startswith("-") or os.path.isfile(item)):
            sys.argv[i] = os.path.abspath(item)
    sys.path.insert(0, root)
    os.chdir(root)


def main() -> None:
    _prepare()
    from app.__main__ import main as app_main

    app_main()


if __name__ == "__main__":
    main()
