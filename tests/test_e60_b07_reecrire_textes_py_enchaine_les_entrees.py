"""Defect of step 60 (validator, round 1): tools/reecrire_textes.py applies the entries of a table one after the
other on the text the previous ones already changed: when the new sentence of an entry is the old sentence of a
later one, the later entry rewrites it again. « Fermer la fenêtre » -> « Fermer », then « Fermer » -> « Quitter »
leaves « Quitter » on both buttons, and nothing warns. Made-up tree in tmp_path; no browser, no window.
"""
import json
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "reecrire_textes.py"

JS = ('(function () {\n'
      '  windowClose.textContent = "Fermer la fenêtre";\n'
      '  panelClose.textContent = "Fermer";\n'
      '})();\n')


def test_an_entry_never_rewrites_the_sentence_an_earlier_entry_wrote(tmp_path):
    root = tmp_path / "depot"
    (root / "app" / "static").mkdir(parents=True)
    (root / "app" / "static" / "a.js").write_bytes(JS.encode("utf-8"))
    table = tmp_path / "table.json"
    table.write_bytes(json.dumps([{"ancienne": "Fermer la fenêtre", "nouvelle": "Fermer"},
                                  {"ancienne": "Fermer", "nouvelle": "Quitter"}], ensure_ascii=False).encode("utf-8"))
    proc = subprocess.run([sys.executable, str(TOOL), str(table), "--racine", str(root)], capture_output=True,
                          text=True, encoding="utf-8")
    assert proc.returncode in (0, 1), "the tool stopped on an error, exit %d" % proc.returncode
    line = (root / "app" / "static" / "a.js").read_bytes().decode("utf-8").splitlines()[1]
    assert "Quitter" not in line, "the sentence written by entry 1 was rewritten by entry 2: " + line.strip()
