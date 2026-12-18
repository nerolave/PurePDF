"""Defect of step 60 (validator, round 1): a test that cites a piece of the old sentence (the head a to_contain_text
reads) is neither changed nor listed by tools/reecrire_textes.py, though the new sentence no longer holds that piece:
the test falls silently after the run. Real case: tests/e2e/test_e47_b06_la_liste_illisible_le_dit_a_l_accueil.py:20
cites « La liste des fichiers récents n'a pas pu être lue », a piece of app/static/recents.js:135. Made-up tree in
tmp_path; no browser, no window.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "reecrire_textes.py"

OLD = "La liste des fichiers récents n'a pas pu être lue : réessayez dans un instant."
NEW = "La liste des fichiers récents est illisible : réessayez dans un instant."
JS = '(function () {\n  note.textContent = "%s";\n})();\n' % OLD
TEST = ('SAID = "La liste des fichiers récents n\'a pas pu être lue"\n'
        '\n'
        '\n'
        'def test_unreadable(page):\n'
        '    expect(page.locator("#rc-home")).to_contain_text(SAID)\n')


def test_a_test_citing_a_piece_the_new_sentence_drops_is_listed(tmp_path):
    root = tmp_path / "depot"
    (root / "app" / "static").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "app" / "static" / "a.js").write_bytes(JS.encode("utf-8"))
    (root / "tests" / "test_recents.py").write_bytes(TEST.encode("utf-8"))
    table = tmp_path / "table.json"
    table.write_bytes(json.dumps([{"ancienne": OLD, "nouvelle": NEW}], ensure_ascii=False).encode("utf-8"))
    proc = subprocess.run([sys.executable, str(TOOL), str(table), "--racine", str(root)], capture_output=True,
                          text=True, encoding="utf-8")
    assert proc.returncode in (0, 1), "the tool stopped on an error, exit %d" % proc.returncode
    page_changed = NEW in (root / "app" / "static" / "a.js").read_bytes().decode("utf-8")
    test_text = (root / "tests" / "test_recents.py").read_bytes().decode("utf-8")
    listed = re.search(r"ambiguous tests/test_recents\.py:\d+", proc.stdout) is not None
    if page_changed:
        assert listed or "n'a pas pu être lue\"" not in test_text, \
            "the page dropped the piece the test cites, and the run lists nothing"
