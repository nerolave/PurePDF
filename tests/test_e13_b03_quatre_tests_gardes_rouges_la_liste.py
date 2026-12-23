"""Step 13, defect B03: four kept tests froze the six tasks of the rail and fell.

Defect: step 13 adds the task « Protection » between « Structure » and « Convertir »;
four kept tests still expected six tasks (order of the rail, keyboard walk, list of
``core.js``, buttons named by the guide) and failed in the suite.

Expected (recipe 13, point 15): each of them, adapted to the seventh task and keeping
what it checks, passes. This test runs them in a new pytest process (the copy tested is
found from this file) and wants exit code 0; it also reads the order of the rail in
``core.js`` so that the adapted tests and the application agree.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
COPY = TESTS.parent
ROOT = next(p for p in [COPY, *COPY.parents] if (p / ".venv").is_dir())
SEVEN = ["Pages", "Ajouter", "Annoter", "Corriger", "Formulaire", "Structure", "Protection", "Convertir"]
KEPT = [
    TESTS / "e2e" / "test_e09_atelier.py::test_rail_holds_the_six_tasks_in_order_pages_first",
    TESTS / "e2e" / "test_e09_atelier.py::test_keyboard_walk_of_the_rail",
    TESTS / "test_e09_interface.py::test_six_tasks_of_the_rail_in_order",
    TESTS / "test_e06_installation.py::test_guide_names_the_buttons_as_displayed",
]


def test_rail_of_core_js_holds_the_seven_tasks():
    core = (COPY / "app" / "static" / "core.js").read_text(encoding="utf-8")
    block = core[core.index("const TASKS = ["):core.index("const OTHER_TASK")]
    assert re.findall(r'label: "([^"]+)"', block) == SEVEN


def test_the_four_kept_tests_pass():
    run = subprocess.run([sys.executable, "-m", "pytest", *map(str, KEPT), "-p", "no:cacheprovider",
                          "-q", "-rA"], cwd=str(ROOT), capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=600)
    assert run.returncode == 0, run.stdout[-6000:] + run.stderr[-2000:]
    assert run.stdout.count("PASSED") == len(KEPT), run.stdout[-3000:]
