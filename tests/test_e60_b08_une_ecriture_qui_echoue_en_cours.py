"""Defect of step 60 (validator, round 1): when tools/reecrire_textes.py cannot write one of the files of a table
(here a test file in read only), the files written before it stay changed: the page says the new sentence, the test
still cites the old one, and the run ends on a Python traceback that names no file already written. Made-up tree in
tmp_path; no browser, no window.
"""
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "reecrire_textes.py"


def test_a_failed_write_leaves_page_and_test_in_step(tmp_path):
    root = tmp_path / "depot"
    (root / "app" / "static").mkdir(parents=True)
    (root / "tests").mkdir()
    page, test = root / "app" / "static" / "a.js", root / "tests" / "test_essai.py"
    page.write_bytes(b'(function () {\n  el.textContent = "Aucun essai ouvert.";\n})();\n')
    test.write_bytes(b'def test_message(el):\n    assert el.textContent == "Aucun essai ouvert."\n')
    table = tmp_path / "table.json"
    table.write_bytes(json.dumps([{"ancienne": "Aucun essai ouvert.", "nouvelle": "Aucun essai."}]).encode("utf-8"))
    os.chmod(test, stat.S_IREAD)
    try:
        subprocess.run([sys.executable, str(TOOL), str(table), "--racine", str(root)], capture_output=True, text=True,
                       encoding="utf-8")
    finally:
        os.chmod(test, stat.S_IREAD | stat.S_IWRITE)
    page_changed = b'"Aucun essai."' in page.read_bytes()
    test_changed = b'"Aucun essai."' in test.read_bytes()
    assert page_changed == test_changed, \
        "page changed: %s, test changed: %s" % (page_changed, test_changed)
