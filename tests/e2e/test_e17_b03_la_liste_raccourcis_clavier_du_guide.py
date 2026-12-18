"""Defect (out of scope): the guide's list of keyboard shortcuts does not cite Ctrl+P.

docs/guide.md, volet « À propos », item « Raccourcis clavier »: Ctrl+O, Ctrl+S,
Ctrl+Maj+S, Ctrl+Z, Ctrl+Y... but not Ctrl+P, added by step 17. The sentence describes the
list of app/static/apropos.js, which lacks Ctrl+P too (known, carried by the arbiter): both
are to follow together. Expected: the item cites Ctrl+P.
"""

from __future__ import annotations

import ast

import pytest

from pathlib import Path

GUIDE = Path(__file__).resolve().parents[2] / "docs" / "guide.md"
VERSIONS = Path(__file__).resolve().parents[2] / "app" / "versions.py"


class PreconditionError(Exception):
    pass


def test_guide_shortcut_list_cites_ctrl_p():
    lines = GUIDE.read_text(encoding="utf-8").splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("* « Raccourcis clavier »")]
    if len(starts) != 1:
        raise PreconditionError(f"one item « Raccourcis clavier » expected, found {len(starts)}")
    item = lines[starts[0]]
    for line in lines[starts[0] + 1:]:
        if not line.startswith("  "):
            break
        item += " " + line.strip()
    if "Ctrl+O" not in item:
        raise PreconditionError(item)
    assert "Ctrl+P" in item, item


def test_apropos_shortcut_list_cites_ctrl_p():
    """The volet « À Propos » shows SHORTCUTS of app/versions.py (apropos.js lists data.shortcuts)."""
    tree = ast.parse(VERSIONS.read_text(encoding="utf-8"))
    found = [node.value for node in tree.body if isinstance(node, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == "SHORTCUTS" for t in node.targets)]
    if len(found) != 1:
        raise PreconditionError(f"one SHORTCUTS list expected, found {len(found)}")
    keys = [entry["keys"] for entry in ast.literal_eval(found[0])]
    if "Ctrl+O" not in keys:
        raise PreconditionError(keys)
    assert "Ctrl+P" in keys, keys
