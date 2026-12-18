"""Defect of step 60 (validator, round 1): the cases of tests/test_e60_style_fr.py are real sentences of the
interface (« À Propos » of app/static/index.html:197 and apropos.js:106, « Rien n'a été converti. » of
scanedit.js:315). A table of step 61 that corrects them makes tools/reecrire_textes.py rewrite those cases as "tests
that cite the sentence": the F9 and F2 samples become clean sentences and the step's own tests fall. The test file
of the step is read here (never written); the tree is made up in tmp_path; no browser, no window.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "tools" / "reecrire_textes.py"


def test_a_table_on_the_interface_never_rewrites_the_samples_of_the_step(tmp_path):
    root = tmp_path / "depot"
    (root / "app" / "static").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "app" / "static" / "apropos.js").write_bytes('(function () {\n  title.textContent = "À Propos";\n})();\n'
                                                       .encode("utf-8"))
    (root / "app" / "static" / "scanedit.js").write_bytes(
        '(function () {\n  Editor.notify("warning", "Rien n\'a été converti." + left);\n})();\n'.encode("utf-8"))
    (root / "tests" / "test_e60_style_fr.py").write_bytes((HERE / "test_e60_style_fr.py").read_bytes())
    table = tmp_path / "table.json"
    table.write_bytes(json.dumps([{"ancienne": "À Propos", "nouvelle": "À propos"},
                                  {"ancienne": "Rien n'a été converti.", "nouvelle": "Aucune page convertie."}],
                                 ensure_ascii=False).encode("utf-8"))
    proc = subprocess.run([sys.executable, str(TOOL), str(table), "--racine", str(root), "--a-sec"],
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode in (0, 1), "the tool stopped on an error, exit %d" % proc.returncode
    rewritten = [line.split("test changed ")[1] for line in proc.stdout.splitlines()
                 if "test changed tests/test_e60_style_fr.py" in line]
    assert not rewritten, "samples of the step's tests that the table would rewrite: %s" % rewritten
