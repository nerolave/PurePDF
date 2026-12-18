"""Step 57, point 20 (defect B04 of step 54): the launcher of the Python copy loses the folder of
the files of « --assembler » and « --cherchable ».

Defect: ``packaging/launcher.py`` made only ``sys.argv[1]`` absolute, then moved to the root of the
repository before ``app.__main__.parse`` read the command line. The files of ``--assembler`` and
``--cherchable`` (``sys.argv[2:]``) were looked for in the root: a file of the folder of the
command was refused « Fichier introuvable », and a name that starts with a dash « Option inconnue ».

Expected: every file of ``--assembler`` and ``--cherchable`` reaches ``parse`` as the file of the
folder where the command was given, by a relative path with a sub folder too, and a name that
starts with a dash stays a file name; an unknown option is still refused.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

import app.__main__ as entry
from fixtures import e54_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROOT = Path(__file__).resolve().parents[1]


def _launcher():
    spec = importlib.util.spec_from_file_location("e57_launcher_probe", ROOT / "packaging" / "launcher.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(monkeypatch, folder: Path, args: list[str]) -> tuple:
    monkeypatch.chdir(folder)
    monkeypatch.setattr(sys, "path", list(sys.path))  # the launcher puts the root first
    monkeypatch.setattr(sys, "argv", ["launcher.py", *args])
    if getattr(sys, "frozen", False):
        raise RuntimeError("precondition: the launcher of the Python copy, not a frozen executable")
    _launcher()._prepare()
    if os.path.normcase(os.getcwd()) != os.path.normcase(str(ROOT)):
        raise RuntimeError("precondition: the launcher moves to the root of the repository")
    return entry.parse(sys.argv[1:])


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "tape"
    e54_pdfs.write_set(folder, {"a.pdf": e54_pdfs.labelled("a"), "-tiret.pdf": e54_pdfs.labelled("t")})
    e54_pdfs.write_set(folder / "sous", {"b.pdf": e54_pdfs.labelled("b")})
    for name in ("a.pdf", "-tiret.pdf", "b.pdf"):
        if (ROOT / name).exists():
            raise RuntimeError("precondition: no file of that name in the root")
    return folder


def test_relative_files_of_assembler_are_those_of_the_folder_of_the_command(folder, monkeypatch):
    asked = _run(monkeypatch, folder, ["--assembler", "a.pdf", "-tiret.pdf", os.path.join("sous", "b.pdf")])
    assert asked == ("assemble", [str(folder / "a.pdf"), str(folder / "-tiret.pdf"),
                                  str(folder / "sous" / "b.pdf")]), asked


def test_relative_file_of_searchable_is_that_of_the_folder_of_the_command(folder, monkeypatch):
    asked = _run(monkeypatch, folder, ["--cherchable", "-tiret.pdf"])
    assert asked == ("searchable", str(folder / "-tiret.pdf")), asked


def test_an_unknown_option_is_still_refused(folder, monkeypatch):
    asked = _run(monkeypatch, folder, ["--assembler", "a.pdf", "-x"])
    assert asked == ("refuse", "Option inconnue : -x"), asked
