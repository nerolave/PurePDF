"""Entry point: ``python -m app [file.pdf]`` (and the frozen executable of step 06).

``--serve [port]`` runs the server alone, for a browser (tests and validation); ``--serve 0
--child`` is the child of the window (step 31, app/window.py), launched by it.

Step 54, the two entries of the menu of Windows on PDF files:

* ``--assembler <pdf> [<pdf> ...]``: one new document made of the files, in the order of their
  names (app/engine/assembler.py). The Explorer may start one process per file: the first gathers
  the others (``window.gather``); one file alone opens as by a double click.
* ``--cherchable <pdf>``: the PDF opens and its text is recognised, as by « Reconnaissance Textuelle du document (OCR) ».

An unknown option, a missing file or no file at all is refused by a message
(``window.say_refusal``) before anything starts: no window, no child, no pipe.
"""

import multiprocessing
import os
import sys

ASSEMBLE = "--assembler"
SEARCHABLE = "--cherchable"
REFUSED = 2  # exit code of a command line refused


def parse(args: list[str]) -> tuple:
    """What the command line asks: ``("serve", port, child)``, ``("open", path or None)``,
    ``("assemble", [paths])``, ``("searchable", path)`` or ``("refuse", message)``."""
    if args[:1] == ["--serve"]:
        rest = [a for a in args[1:] if a != "--child"]
        return ("serve", int(rest[0]) if rest else 0, "--child" in args[1:])
    if not args:
        return ("open", None)
    first, rest = args[0], args[1:]
    if first in (ASSEMBLE, SEARCHABLE):
        if not rest:
            return ("refuse", "Aucun fichier n'a été donné : choisissez un ou plusieurs PDF dans l'Explorateur.")
        for item in rest:
            if item.startswith("-") and not os.path.isfile(item):
                return ("refuse", f"Option inconnue : {item}")
        if first == SEARCHABLE and len(rest) > 1:
            return ("refuse", "« Rendre cherchable » prend un seul PDF à la fois.")
        if len(rest) > _max_files():
            return ("refuse", too_many())
        missing = [item for item in rest if not os.path.isfile(item)]
        if missing:
            return ("refuse", "Fichier introuvable : " + ", ".join(missing))
        if first == SEARCHABLE:
            return ("searchable", os.path.abspath(rest[0]))
        return ("assemble", [os.path.abspath(p) for p in rest])
    if first.startswith("-") and not os.path.isfile(first):
        return ("refuse", f"Option inconnue : {first}")
    return ("open", first)


def _max_files() -> int:
    from app.window import ASSEMBLE_MAX_FILES

    return ASSEMBLE_MAX_FILES


def too_many() -> str:
    """The refusal of more files than one « Assembler » takes, on one command line or gathered."""
    return f"Plus de {_max_files()} fichiers ont été choisis : assemblez-les en plusieurs fois."


def unique(paths: list[str]) -> list[str]:
    """``paths`` with each file once (full path, case folded), in their first order."""
    seen, kept = set(), []
    for path in paths:
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            kept.append(path)
    return kept


def main() -> None:
    multiprocessing.freeze_support()
    # A frozen executable without console has no standard streams.
    no_console = sys.stdout is None or sys.stderr is None
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    from app import window
    from app.window import run, serve

    window._NO_CONSOLE = no_console
    asked = parse(sys.argv[1:])
    kind = asked[0]
    if kind == "serve":
        # Server alone: prints the address (to the window that launched it with --child).
        serve(asked[1], child=asked[2])
    elif kind == "refuse":
        window.say_refusal(asked[1])
        sys.exit(REFUSED)
    elif kind == "assemble":
        lot = window.gather(asked[1])
        if lot is None:
            return  # another process of the same « Assembler » gathers this file
        lot = unique(lot)  # the engine puts them in the order of their names
        if len(lot) > _max_files():  # step 65 (B18): the bound holds for the lot gathered too
            window.say_refusal(too_many())
            sys.exit(REFUSED)
        if len(lot) == 1:
            run(lot[0])  # one file: it opens as by a double click
        else:
            run(action=("assemble", lot))
    elif kind == "searchable":
        run(action=("searchable", asked[1]))
    else:
        run(asked[1])


if __name__ == "__main__":
    main()
