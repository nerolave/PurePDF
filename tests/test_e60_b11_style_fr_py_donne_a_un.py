"""Defect of step 60 (validator, round 1): in an HTML file, tools/style_fr.py gives a finding the line where its text
node starts in the source (often the line of the tag before it), not the line where the words are written: a text
written on the line after its opening tag, or a word on the second line of a node, is reported one line too high.
Real case: the banner « Ce PDF est signé numériquement : ... » of app/static/index.html:117 is reported at line 116.
Made-up tree in tmp_path; no browser, no window.
"""
import json
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "style_fr.py"

HTML = """<!doctype html>
<html lang="fr">
<body>
<div class="banner">
  <svg class="ic" aria-hidden="true"><use href="#i-alert"/></svg>
  Le fichier est enregistré avec succès.
</div>
<p>Une première ligne du paragraphe,
  puis ci dessous la suite.</p>
</body>
</html>
"""


def test_each_finding_of_the_page_names_the_line_of_its_words(tmp_path):
    (tmp_path / "app" / "static").mkdir(parents=True)
    (tmp_path / "app" / "static" / "index.html").write_bytes(HTML.encode("utf-8"))
    proc = subprocess.run([sys.executable, str(TOOL), "--racine", str(tmp_path), "--perimetre", "interface",
                           "--sans-termes", "--json"], capture_output=True, text=True, encoding="utf-8")
    lines = {c["motif"]: c["ligne"] for c in json.loads(proc.stdout)["constats"]}
    assert lines.get("F2.avec_succes") == 6, "« avec succès » is on line 6, reported %s" % lines.get("F2.avec_succes")
    assert lines.get("F1.compose") == 9, "« ci dessous » is on line 9, reported %s" % lines.get("F1.compose")
