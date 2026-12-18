"""Defect B01 of step 60: the help, the error messages and the output of tools/style_fr.py and
tools/reecrire_textes.py were written in French, against convention 1 of CLAUDE.md (code, logs and error messages in
English). The options (--perimetre, --a-sec...) and the keys of the table ("ancienne", "nouvelle", "fichier") stay as
the recipe names them. The data a tool quotes (a sentence of the table, an extract of the page, a file path) is French
by nature and is cut out before reading. Made-up trees in tmp_path; no browser, no window.
"""
# reecrire_textes: samples
import json
import re
import subprocess
import sys
from pathlib import Path

from fixtures import e60_textes as fx

ROOT = Path(__file__).resolve().parent.parent
STYLE = ROOT / "tools" / "style_fr.py"
REECRIRE = ROOT / "tools" / "reecrire_textes.py"

FRENCH = re.compile(r"[àâçéèêëîïôûùüÿœ«»]|\b(?:le|la|les|des|du|une|est|sont|aucun|aucune|fichier|fichiers|erreur|"
                    r"table refusée|remplacée|ambiguë|changé|écrits?|lus|constats?|refus|introuvable|illisible|"
                    r"phrase|phrases)\b", re.I)
QUOTED = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|«[^»]*»")
PATH_LINE = re.compile(r"\S+:\d+")


def run(tool, *args):
    proc = subprocess.run([sys.executable, str(tool), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8")
    return proc.returncode, proc.stdout, proc.stderr


def own_words(line):
    """The words a tool writes itself: quoted data and file:line cut out."""
    return PATH_LINE.sub(" ", QUOTED.sub(" ", line))


def french_lines(text):
    return [line for line in text.splitlines() if FRENCH.search(own_words(line))]


def test_help_of_both_tools_is_english():
    for tool in (STYLE, REECRIRE):
        code, out, err = run(tool, "--help")
        assert code == 0, err
        assert not french_lines(out), (tool.name, french_lines(out))
        assert re.search(r"\b(?:the|of|and)\b", out), out


def test_output_and_errors_of_reecrire_textes_are_english(tmp_path):
    root = tmp_path / "depot"
    fx.lay_out_rewrite(root)
    old, new = "Aucun essai ouvert pour le moment.", "Aucun essai ouvert."
    seen = []

    def table(entries):
        path = tmp_path / ("table%d.json" % len(list(tmp_path.glob("table*.json"))))
        path.write_bytes(json.dumps(entries, ensure_ascii=False).encode("utf-8"))
        return path

    runs = [
        (0, table([{"ancienne": old, "nouvelle": new}]), "--a-sec"),
        (1, table([{"ancienne": old, "nouvelle": new}, {"ancienne": "Une phrase absente.", "nouvelle": "x"}]), ),
        (1, table([{"ancienne": "Les ${n} pages d'essai sont prêtes.", "nouvelle": "Pages prêtes."}]), ),
        (2, table([{"ancienne": old}]), ),
        (2, table({"phrases": 3}), ),
        (0, table([{"ancienne": old, "nouvelle": new}]), ),
    ]
    for expected, path, *extra in runs:
        code, out, err = run(REECRIRE, path, "--racine", root, *extra)
        assert code == expected, out + err
        seen += [out, err]
    code, out, err = run(REECRIRE, tmp_path / "absent.json", "--racine", root)
    assert code == 2 and err.strip()
    seen += [out, err]
    code, out, err = run(REECRIRE, path, "--racine", tmp_path / "absent")
    assert code == 2 and err.strip()
    seen += [out, err]
    joined = "\n".join(seen)
    assert "ambiguous" in joined and "replaced" in joined and "refused" in joined and "dry run" in joined
    assert not french_lines(joined), french_lines(joined)


def test_output_and_errors_of_style_fr_are_english(tmp_path):
    fx.lay_out(tmp_path)
    seen = []
    for args in (("--sans-termes",), ("--motifs", "--exemples", "1"), ("--famille", "F2")):
        code, out, err = run(STYLE, "--racine", tmp_path, *args)
        assert code == 1, err
        # finding rows (tab separated) and example rows (indented) quote the page: only the tool's own lines count
        seen += [line for line in out.splitlines() if not line.startswith(" ") and "\t" not in line]
        seen += [line.split("\t")[0] + "\t" + line.split("\t")[1] for line in out.splitlines()
                 if line.count("\t") >= 3]
        seen.append(err)
    code, out, err = run(STYLE, "--racine", tmp_path / "absent")
    assert code == 2 and err.strip()
    seen.append(err)
    (tmp_path / "docs" / "charte-redaction.md").unlink()
    code, out, err = run(STYLE, "--racine", tmp_path)
    assert code == 2 and err.strip()
    seen.append(err)
    code, out, err = run(STYLE, "--racine", tmp_path, "--sans-termes", "--termes")
    assert code == 2 and err.strip()
    seen.append(err)
    joined = "\n".join(seen)
    assert "total" in joined and "texts read" in joined
    assert not french_lines(joined), french_lines(joined)
