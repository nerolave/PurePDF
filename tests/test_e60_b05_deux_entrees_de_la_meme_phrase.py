"""Defect of step 60 (validator, round 1): the entry "fichier" is made for a sentence that lives in several places
with different meanings. With two entries of the same old sentence, each aimed at its own file, the second entry no
longer sees the first file (already rewritten) and changes every test that cites the sentence, those of the first
file included: the test of the panel ends up asking for the button of the window. Made-up tree in tmp_path.
"""
import json
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "reecrire_textes.py"

FILES = {
    "app/static/a.js": '(function () {\n  panelClose.textContent = "Fermer";\n})();\n',
    "app/static/b.js": '(function () {\n  windowClose.textContent = "Fermer";\n})();\n',
    "tests/test_panneau.py": 'def test_panel(page):\n'
                             '    page.locator("#panel").get_by_role("button", name="Fermer").click()\n',
    "tests/test_fenetre.py": 'def test_window(page):\n'
                             '    page.locator("#window").get_by_role("button", name="Fermer").click()\n',
}


def test_a_test_of_the_first_file_never_gets_the_sentence_of_the_second(tmp_path):
    root = tmp_path / "depot"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text.encode("utf-8"))
    table = tmp_path / "table.json"
    table.write_bytes(json.dumps([
        {"ancienne": "Fermer", "nouvelle": "Fermer le panneau", "fichier": "app/static/a.js"},
        {"ancienne": "Fermer", "nouvelle": "Fermer la fenêtre", "fichier": "app/static/b.js"},
    ], ensure_ascii=False).encode("utf-8"))
    proc = subprocess.run([sys.executable, str(TOOL), str(table), "--racine", str(root)], capture_output=True,
                          text=True, encoding="utf-8")
    assert proc.returncode in (0, 1), "the tool stopped on an error, exit %d" % proc.returncode
    panel = (root / "tests" / "test_panneau.py").read_bytes().decode("utf-8")
    assert 'name="Fermer la fenêtre"' not in panel, \
        "the test of the panel now cites the button of the window: " + panel.splitlines()[1].strip()
