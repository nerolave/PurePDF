"""Step 13, defect B09: point 12 held in part, no test read the contract it states.

Defect: nothing checked that the contract at the head of ``app/static/core.js`` names the
task « protection », nor that the head of ``app/engine/structure.py`` describes the new route
``POST /api/structure/write`` and its settings; removing them broke no test.

Expected (recipe 13, point 12): the head comment of ``core.js`` (its first ``/* ... */``
block only) names the task « Protection » of the rail, the panel id ``"protection"`` and the
task value ``"protection"``; the docstring of ``structure.py`` (only it) names the route
``POST /api/structure/write``, ``write_settings`` and each of its settings.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ("opening", "permissions", "owner", "current_owner_password", "watermark")


def core_head() -> str:
    text = (ROOT / "app" / "static" / "core.js").read_text(encoding="utf-8")
    match = re.match(r"\s*/\*(.*?)\*/", text, re.S)
    assert match, "core.js does not start with a comment"
    return re.sub(r"\s*\n\s*\*\s*", " ", match.group(1))


def structure_head() -> str:
    tree = ast.parse((ROOT / "app" / "engine" / "structure.py").read_text(encoding="utf-8"))
    head = ast.get_docstring(tree)
    assert head, "structure.py has no module docstring"
    return re.sub(r"\s+", " ", head)


def check_core_contract() -> None:
    head = core_head()
    missing = [needle for needle in ("Structure, Protection, Convertir", '"protection" -> Protection',
                                     '"structure", "protection", "convertir"')
               if needle not in head]
    assert not missing, f"core.js head lacks {missing}"


def check_structure_contract() -> None:
    head = structure_head()
    missing = [needle for needle in ("POST /api/structure/write", "write_settings(")
               if needle not in head]
    missing += [f"``{key}``" for key in SETTINGS if f"``{key}``" not in head]
    missing += [mode for mode in ('"none"', '"keep"', '"new"') if mode not in head]
    assert not missing, f"structure.py head lacks {missing}"


def test_core_contract_names_the_protection_task():
    check_core_contract()


def test_structure_head_describes_the_write_route_and_its_settings():
    check_structure_contract()
