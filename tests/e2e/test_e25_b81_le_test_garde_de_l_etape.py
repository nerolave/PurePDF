"""Step 25, B81: the kept test of step 16 that reads the question of ``writeApart`` in ``pages.js``.

Defect: B69 of step 25 changed that question into ``window.confirm(unprotectText || "...")``; the regular
expression of ``test_no_text_says_that_saving_removes_a_protection`` (step 16) no longer found it and the
test fell with an AttributeError in the whole suite (filet of round 1). Commit 6450496 makes it read the
question in its new form and extends it to the texts of B69. This module runs that kept test under the
name of the defect, loaded from the file next to it (never from another copy of the repository).
"""

from __future__ import annotations

import importlib.util
import pathlib

_FILE = pathlib.Path(__file__).with_name("test_e16_sauvegarde_protection_page.py")
_spec = importlib.util.spec_from_file_location("e25_b81_e16", _FILE)
_e16 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_e16)


def test_the_kept_test_of_step_16_reads_the_question_of_write_apart(page):
    _e16.test_no_text_says_that_saving_removes_a_protection(page)
