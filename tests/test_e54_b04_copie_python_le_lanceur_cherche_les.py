"""Step 54, security pass t1: the launcher of the Python copy loses the folder of the files of
« --assembler » and « --cherchable ».

Defect: ``packaging/launcher.py`` (the program of the commands ``installer.ps1`` writes, and of a
command typed with the Python copy) makes only ``sys.argv[1]`` absolute, then moves to the root of
the repository before ``app.__main__`` reads the command line. With the options of step 54 the files
are ``sys.argv[2:]``: a relative path typed in a folder is looked for in the root of the repository.
An existing file is refused as « Fichier introuvable » (or a file of the same name in the root is
taken instead), and a file whose name starts with a dash is refused as « Option inconnue ».

Expected: the files of ``--assembler`` and ``--cherchable`` arrive at ``app.__main__.parse`` as the
files of the folder where the command was given, a leading dash included (recipe 54, points 5 and 9;
the launcher's own rule: « a relative argument is made absolute first, against the folder it was
given in »).
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import app.__main__ as entry
from fixtures import e54_pdfs

ROOT = Path(__file__).resolve().parents[1]


def _launcher():
    spec = importlib.util.spec_from_file_location("e54_launcher_probe", ROOT / "packaging" / "launcher.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_relative_files_of_assembler_keep_the_folder_they_were_typed_in(tmp_path, monkeypatch):
    folder = tmp_path / "tape"
    names = ["a.pdf", "-tiret.pdf"]
    e54_pdfs.write_set(folder, {name: e54_pdfs.labelled(name) for name in names})
    monkeypatch.chdir(folder)
    monkeypatch.setattr(sys, "path", list(sys.path))  # the launcher puts the root first
    monkeypatch.setattr(sys, "argv", ["launcher.py", "--assembler", *names])
    # precondition: the files are in the folder of the command, and none of that name in the root
    if not all(os.path.isfile(name) for name in names) or any((ROOT / name).exists() for name in names):
        raise RuntimeError("precondition: the files exist in the folder of the command only")
    if getattr(sys, "frozen", False):
        raise RuntimeError("precondition: the launcher of the Python copy, not a frozen executable")

    _launcher()._prepare()
    asked = entry.parse(sys.argv[1:])

    assert asked == ("assemble", [str(folder / name) for name in names]), asked
