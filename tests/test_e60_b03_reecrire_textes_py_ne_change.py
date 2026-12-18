"""Defect of step 60 (validator, round 1): tools/reecrire_textes.py neither changes nor lists a test that cites the
whole sentence in two adjacent Python literals (implicit concatenation). The page changes, the test keeps the old
sentence, and the run says nothing. Real case: protection_not_kept of app/static/core.js:235, cited so by
tests/e2e/test_e16_sauvegarde_protection_page.py:30. Made-up tree in tmp_path; no browser, no window.
"""
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "reecrire_textes.py"

OLD = "La protection de ce PDF n'a pas pu être gardée telle quelle. Le fichier d'origine est intact."
NEW = "La protection de ce PDF n'a pas pu être gardée. Le fichier d'origine est intact."
JS = ('(function () {\n'
      '  el.textContent = "La protection de ce PDF n\'a pas pu être gardée telle quelle. Le fichier d\'origine est '
      'intact.";\n'
      '})();\n')
TEST = ('NOT_KEPT = ("La protection de ce PDF n\'a pas pu être gardée telle quelle. "\n'
        '            "Le fichier d\'origine est intact.")\n'
        '\n'
        '\n'
        'def test_not_kept(page):\n'
        '    assert page.text == NOT_KEPT\n')


def test_a_test_citing_the_sentence_in_two_literals_is_changed_or_listed(tmp_path):
    root = tmp_path / "depot"
    (root / "app" / "static").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "app" / "static" / "a.js").write_bytes(JS.encode("utf-8"))
    (root / "tests" / "test_protection.py").write_bytes(TEST.encode("utf-8"))
    table = tmp_path / "table.json"
    table.write_bytes(json.dumps([{"ancienne": OLD, "nouvelle": NEW}], ensure_ascii=False).encode("utf-8"))
    proc = subprocess.run([sys.executable, str(TOOL), str(table), "--racine", str(root)], capture_output=True,
                          text=True, encoding="utf-8")
    page_changed = NEW in (root / "app" / "static" / "a.js").read_bytes().decode("utf-8")
    tree = ast.parse((root / "tests" / "test_protection.py").read_bytes().decode("utf-8"))
    cited = next(node.value.value for node in tree.body if isinstance(node, ast.Assign))
    listed = re.search(r"ambiguous tests/test_protection\.py:\d+", proc.stdout) is not None
    assert proc.returncode in (0, 1), "the tool stopped on an error, exit %d" % proc.returncode
    if page_changed:
        assert cited == NEW or listed, \
            "the page now says the new sentence, the test still cites the old one, and the run lists nothing"
