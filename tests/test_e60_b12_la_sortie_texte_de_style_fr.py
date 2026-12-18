"""Defect of step 60 (validator, round 1): point 6 of the recipe asks tools/style_fr.py to sort its findings by
family and by file. The text output lists them in the order of the texts read, families mixed: in one file, an F8
line, then an F5 line, then F8 again (as on the first lines of the survey of app/static/index.html). Made-up tree
in tmp_path; no browser, no window.
"""
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "style_fr.py"

HTML = """<!doctype html>
<html lang="fr">
<body>
<p>Le document est prêt :</p>
<p>Le moteur ne répond plus.</p>
<p>Fermer la fenêtre ?</p>
</body>
</html>
"""


def test_findings_of_a_family_in_a_file_are_listed_together(tmp_path):
    (tmp_path / "app" / "static").mkdir(parents=True)
    (tmp_path / "app" / "static" / "index.html").write_bytes(HTML.encode("utf-8"))
    proc = subprocess.run([sys.executable, str(TOOL), "--racine", str(tmp_path), "--perimetre", "interface",
                           "--sans-termes"], capture_output=True, text=True, encoding="utf-8")
    rows = [line.split("\t") for line in proc.stdout.splitlines() if line.count("\t") >= 3]
    keys = [(row[0], row[2].rsplit(":", 1)[0]) for row in rows]
    assert len(keys) >= 3, "%d finding lines" % len(keys)
    groups = [k for i, k in enumerate(keys) if i == 0 or keys[i - 1] != k]
    assert len(groups) == len(set(groups)), "families mixed in the listing: %s" % [k[0] for k in keys]
