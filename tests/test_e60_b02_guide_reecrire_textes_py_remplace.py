"""Defect of step 60 (validator, round 1): in the guide, tools/reecrire_textes.py replaces a sentence that only
begins with the old one, and takes the head of any line for the start of a sentence, even inside a sentence that
wraps. Real case: the label « Ouvrir un PDF » (app/static/index.html) would rewrite the guide's item « Ouvrir un PDF
protégé sans son mot de passe : ... » (docs/guide.md:1254). Made-up tree in tmp_path; no browser, no window.
"""
import json
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "reecrire_textes.py"

HTML = ('<!doctype html>\n<html lang="fr">\n<body>\n'
        '<button type="button">Ouvrir un PDF</button>\n'
        '</body>\n</html>\n')
GUIDE = ("# Guide d'essai\n"
         "\n"
         "Ouvrir un PDF protégé demande son mot de passe.\n"
         "\n"
         "* Ouvrir un PDF depuis l'Explorateur : un double clic suffit.\n"
         "\n"
         "Le premier bouton masque le panneau et le rouvre (« Afficher le\n"
         "volet de navigation »). Tirez le bord du volet pour l'élargir.\n")


def lay_out(tmp_path):
    root = tmp_path / "depot"
    (root / "app" / "static").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "app" / "static" / "index.html").write_bytes(HTML.encode("utf-8"))
    (root / "docs" / "guide.md").write_bytes(GUIDE.encode("utf-8"))
    return root


def rewrite(tmp_path, root, entries):
    table = tmp_path / "table.json"
    table.write_bytes(json.dumps(entries, ensure_ascii=False).encode("utf-8"))
    subprocess.run([sys.executable, str(TOOL), str(table), "--racine", str(root)], capture_output=True, text=True,
                   encoding="utf-8")
    return (root / "docs" / "guide.md").read_bytes().decode("utf-8")


def test_a_label_is_never_replaced_at_the_head_of_a_longer_sentence_of_the_guide(tmp_path):
    root = lay_out(tmp_path)
    guide = rewrite(tmp_path, root, [{"ancienne": "Ouvrir un PDF", "nouvelle": "Choisir un PDF"}])
    assert "Ouvrir un PDF protégé demande son mot de passe." in guide, \
        "a longer sentence that only begins with the label was rewritten: " + guide.splitlines()[2]
    assert "* Ouvrir un PDF depuis l'Explorateur : un double clic suffit." in guide, \
        "a longer list item that only begins with the label was rewritten: " + guide.splitlines()[4]


def test_the_head_of_a_wrapped_line_is_not_the_start_of_a_sentence(tmp_path):
    root = lay_out(tmp_path)
    guide = rewrite(tmp_path, root, [{"ancienne": "volet", "nouvelle": "panneau"}])
    assert "(« Afficher le\nvolet de navigation »)" in guide, \
        "a word in the middle of a wrapped sentence was rewritten: " + guide.splitlines()[7]
