"""Defect of step 60 (validator, round 1): tools/style_fr.py does not read a shown French literal of a script when it
has no accented letter and none of the small words of its list, nor one that holds a semicolon. Shapes taken from the
interface: a message (app/static/core.js:2267 "Document ouvert : "), a text for the screen reader (cocher.js:248
"Outil Cocher"), a confirmation question (overlay.js:1113 " Continuer ?"), a tooltip (pinceau.js:30), a heading
(apropos.js:78 "Raccourcis clavier"). Their findings are lost: a script whose only text breaks a rule exits 0.
Made-up tree in tmp_path; no browser, no window.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "style_fr.py"
_spec = importlib.util.spec_from_file_location("style_fr_e60_sans_accent", TOOL)
style_fr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(style_fr)

JS = """(function () {
  Editor.notify("success", "Document ouvert : " + info.name);
  bar.setAttribute("aria-label", "Outil Cocher");
  if (!window.confirm(question + " Continuer ?")) return;
  const LABEL = "Reproduire la mise en forme (Ctrl+Maj+C) ; double clic pour l'appliquer plusieurs fois";
  section(body, "about-shortcuts", "Raccourcis clavier");
  el.title = "Veuillez patienter.";
})();
"""
SHOWN = ("Document ouvert :", "Outil Cocher", "Continuer ?", "Reproduire la mise en forme",
         "Raccourcis clavier", "Veuillez patienter.")


def lay_out(tmp_path, js):
    (tmp_path / "app" / "static").mkdir(parents=True)
    (tmp_path / "app" / "static" / "a.js").write_bytes(js.encode("utf-8"))
    return tmp_path


def test_shown_french_without_accent_is_read(tmp_path):
    lay_out(tmp_path, JS)
    texts = [u.text for u in style_fr.collect(tmp_path, "interface")]
    missed = [s for s in SHOWN if not any(s in t for t in texts)]
    assert not missed, "shown French texts not read: %s" % missed


def test_a_script_whose_only_text_breaks_a_rule_exits_one(tmp_path):
    lay_out(tmp_path, '(function () {\n  Editor.notify("success", "Document ouvert : " + info.name);\n})();\n')
    proc = subprocess.run([sys.executable, str(TOOL), "--racine", str(tmp_path), "--perimetre", "interface",
                           "--sans-termes", "--json"], capture_output=True, text=True, encoding="utf-8")
    code, data = proc.returncode, json.loads(proc.stdout)
    read, found = data["textes_lus"]["interface"], len(data["constats"])
    assert code == 1 and found > 0, "exit %d, %d text read, %d finding" % (code, read, found)
