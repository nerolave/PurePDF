"""Step 60: tools/style_fr.py, the survey of the shown French text, on made-up texts only (tests/fixtures/e60_textes.py).

No browser, no server, no window: the tool is called as a function and as a command on a tree laid in tmp_path.
Its sentences are samples of faults, some of the shape of the interface: a table never rewrites them.
"""
# reecrire_textes: samples
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from fixtures import e60_textes as fx

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "style_fr.py"
_spec = importlib.util.spec_from_file_location("style_fr_e60", TOOL)
style_fr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(style_fr)

TERMES = [{"notion": "zone de droite", "terme": "panneau", "variantes": ["volet", "volets"],
           "exceptions": ["volet roulant"]}]


def motifs(text, termes=TERMES):
    return [motif for _, motif, _, _ in style_fr.detect(text, termes)]


def run(*args):
    proc = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8")
    return proc.returncode, proc.stdout, proc.stderr


# ------------------------------------------------------------------------------------------------ each family found
@pytest.mark.parametrize("text, motif", [
    ("Les pages ci dessous.", "F1.compose"),
    ("Cochez la case, c'est à dire la première.", "F1.compose"),
    ("Déposez le ici.", "F1.imperatif"),
    ("Le fichier est peut être ouvert.", "F1.peut_etre"),
    ("Rien n'a été enregistré.", "F2.rien_fait"),
    ("Le document est occupé : rien n'a changé.", "F2.rien_fait"),
    ("La page n'a pas pu être lue : rien n'y a été changé.", "F2.rien_fait"),
    ("Rien n'a été converti.", "F2.rien_fait"),
    ("Veuillez patienter.", "F2.veuillez"),
    ("N'hésitez pas à réessayer.", "F2.formule"),
    ("Fichier enregistré avec succès.", "F2.avec_succes"),
    ("Une erreur est survenue.", "F2.erreur_vague"),
    ("Êtes-vous sûr de vouloir fermer ?", "F2.etes_vous_sur"),
    ("Fermez le volet de droite.", "F3.panneau"),
    ("Erreur : le fichier : introuvable.", "F4.deux_points"),
    ("Le moteur s'est arrêté.", "F5.mot_dev"),
    ("Refaites ce geste.", "F5.mot_dev"),
    ("Valeur invalide.", "F5.invalide"),
    ("La taille se calcule à l'ouverture.", "F5.pronominale"),
    ("Environ ~3 pages.", "F6.symbole"),
    ("Fichier de 12 MB.", "F6.unite_anglaise"),
    ("Zoom à 50%.", "F6.pourcent_colle"),
    ("Chargement...", "F6.trois_points"),
    ("Ouvrir — puis fermer.", "F7.tiret"),
    ("Page 1 - suite.", "F7.tiret"),
    ("Erreur: le fichier manque.", "F8.sans_espace"),
    ("Fermer ?", "F8.espace_simple"),
    ("Erreur : le fichier manque.", "F8.espace_simple"),
    ("À Propos", "F9.casse_titre"),
    ("Enregistrer Sous", "F9.casse_titre"),
    ('Cliquez sur "Ouvrir" en haut.', "F10.guillemets_droits"),
])
def test_each_motif_is_found(text, motif):
    assert motif in motifs(text), motifs(text)


def test_every_family_has_a_case():
    found = set()
    for text in ("Les pages ci dessous.", "Veuillez patienter.", "Fermez le volet.", "A : b : c.", "Le moteur.",
                 "Chargement...", "Un — deux.", "Erreur : x.", "À Propos", 'Le bouton "Ouvrir" ici.'):
        found |= {family for family, _, _, _ in style_fr.detect(text, TERMES)}
    assert found == set(style_fr.FAMILIES)


def test_a_breaking_space_is_reported_a_no_break_one_is_not():
    assert "F8.espace_simple" in motifs("Erreur : x")
    assert "F8.espace_simple" not in motifs("Erreur : x")
    assert "F8.espace_simple" not in motifs("Fermer ?")
    assert "F8.espace_simple" not in motifs("Zoom 100 %")


# ------------------------------------------------------------------------------------------------ false friends left
# Each case below was a false alert of a first motif, read on the interface or the guide of the editor (point 7 of the
# recipe), or is a form the charter calls correct.
@pytest.mark.parametrize("text, family", [
    ("Choisissez le fichier puis validez.", "F1"),          # an article, not a pronoun
    ("Ce fichier peut être fermé par un autre programme.", "F1"),   # the verb, not the adverb
    ("Vous pouvez le déposer ici.", "F1"),                  # a subject before the verb
    ("Rien n'est écrit avant « Valider ».", "F2"),          # a description in the present, not the closing formula
    ("Le message dit « Rien n'a été appliqué : la page : illisible. »", "F2"),   # a citation of the screen
    ("Le message dit « Rien n'a été appliqué : la page : illisible. »", "F4"),
    ("Retirez les caractères < > : \" | ? * puis réessayez.", "F4"),   # a colon cited among signs
    ("Ajustez le zoom d'un geste.", "F5"),                  # the idiom "d'un geste"
    ("Le journal s'ouvre dans le Bloc-notes.", "F5"),       # an event, not a pronominal rule
    ("Seule exception, voulue.", "F5"),                     # plain French
    ("PyMuPDF sous AGPL, pywebview et WebView2.", "F5"),    # names of the licences, never rewritten
    ("Son compte s'affiche (« ×5 ») à côté.", "F6"),         # the sign cited as the screen shows it
    ("Mode 0 pour Automatique", "F9"),                      # a value cited, not a label in title case
    ("Ouvrir avec PurePDF", "F9"),                    # a proper noun
    ("Réunion à 13:30.", "F8"),                             # a time
    ("Un store de volet roulant.", "F3"),                   # the exception of the term
    ("Le mot-clé et la page 1-3.", "F7"),                   # hyphens, not dashes
])
def test_false_friend_is_left(text, family):
    found = [f for f, _, _, _ in style_fr.detect(text, TERMES)]
    assert family not in found, style_fr.detect(text, TERMES)


def test_an_exception_protects_only_its_own_occurrence():
    found = style_fr.detect("Le volet roulant cache le volet de droite.", TERMES)
    assert [extract for f, _, _, extract in found if f == "F3"] == ["volet"]


# ------------------------------------------------------------------------------------------------ extraction
def test_script_reads_only_shown_french(tmp_path):
    fx.lay_out(tmp_path, js="", html=fx.HTML_SAIN, guide=fx.GUIDE_SAIN)
    texts = [u.text for u in style_fr.collect(tmp_path, "interface") if u.fichier == "app/static/b.js"]
    assert "Le journal s'ouvre dans le Bloc-notes." in texts
    joined = "\n".join(texts)
    for code in ("Zoom arrière", "Échec du chargement", "/api/pages", "Fermer le volet", "File not found",
                 "Options", "ci dessous", "veuillez noter", "Escape"):
        assert code not in joined, code


def test_html_reads_text_and_shown_attributes_not_script_nor_svg(tmp_path):
    fx.lay_out(tmp_path, guide=fx.GUIDE_SAIN, extra_js=None, js="")
    texts = [u.text for u in style_fr.collect(tmp_path, "interface")]
    assert "Enregistrer Sous" in texts and "Veuillez patienter" in texts
    assert "Déposez le ici, puis fermez le volet." in texts
    assert not any("Rien n'a été fait" in t or "Ci dessous" in t for t in texts)


def test_a_chain_of_literals_is_one_text_with_the_line_of_each_piece(tmp_path):
    fx.lay_out(tmp_path, html=fx.HTML_SAIN, guide=fx.GUIDE_SAIN, extra_js=None)
    units = {u.text: u for u in style_fr.collect(tmp_path, "interface")}
    unit = units["Le document VAR a changé : la page : refusée."]
    assert unit.line_at(0) == 14 and unit.line_at(len(unit.text) - 3) == 15
    template = units["Les VAR pages se lisent dans le volet de gauche."]
    assert template.line_at(template.text.index("volet")) == 17


def test_guide_reads_prose_not_code(tmp_path):
    fx.lay_out(tmp_path, html=fx.HTML_SAIN, js="", extra_js=None)
    texts = [u.text for u in style_fr.collect(tmp_path, "guide")]
    assert "Une phrase saine du guide. La deuxième phrase est rien n'a été fait mais coupée." in texts
    assert "Un élément de liste qui dit ci dessous, sans VAR lu." in texts
    assert "Erreur: cellule" in texts
    assert not any("dans un bloc de code" in t for t in texts)


# ------------------------------------------------------------------------------------------------ command
def test_each_perimeter_alone(tmp_path):
    fx.lay_out(tmp_path)
    code, out, _ = run("--racine", tmp_path, "--perimetre", "interface", "--json")
    data = json.loads(out)
    assert code == 1 and set(data["textes_lus"]) == {"interface"}
    assert data["constats"] and all(c["fichier"].startswith("app/static/") for c in data["constats"])
    code, out, _ = run("--racine", tmp_path, "--perimetre", "guide", "--json")
    data = json.loads(out)
    assert code == 1 and set(data["textes_lus"]) == {"guide"}
    assert data["constats"] and all(c["fichier"] == "docs/guide.md" for c in data["constats"])
    assert not any("engine" in c["fichier"] for c in data["constats"])


def test_json_output_names_family_motif_file_line_extract(tmp_path):
    fx.lay_out(tmp_path)
    code, out, _ = run("--racine", tmp_path, "--json")
    data = json.loads(out)
    assert code == 1 and data["perimetre"] == "tous" and set(data["textes_lus"]) == {"interface", "guide"}
    keys = {"perimetre", "famille", "motif", "fichier", "ligne", "extrait", "texte"}
    assert all(set(c) == keys for c in data["constats"])
    by_line = {(c["fichier"], c["ligne"], c["motif"]) for c in data["constats"]}
    assert ("app/static/index.html", 6, "F2.avec_succes") in by_line
    assert ("app/static/index.html", 7, "F3.panneau") in by_line
    assert ("app/static/index.html", 7, "F1.imperatif") in by_line
    assert ("app/static/a.js", 2, "F5.mot_dev") in by_line
    assert ("app/static/a.js", 14, "F4.deux_points") in by_line
    assert ("app/static/a.js", 18, "F1.compose") in by_line
    assert ("app/static/a.js", 18, "F3.page vierge") in by_line
    assert ("docs/guide.md", 5, "F1.compose") not in by_line
    assert ("docs/guide.md", 4, "F2.rien_fait") in by_line
    assert ("docs/guide.md", 11, "F1.compose") in by_line
    assert ("docs/guide.md", 15, "F8.sans_espace") in by_line
    assert not any(c["fichier"] == "app/static/b.js" for c in data["constats"] if c["famille"] != "F8"), \
        [c for c in data["constats"] if c["fichier"] == "app/static/b.js"]


def test_exit_code_zero_without_finding(tmp_path):
    fx.lay_out(tmp_path, html=fx.HTML_SAIN, js="", extra_js=None, guide=fx.GUIDE_SAIN)
    code, out, _ = run("--racine", tmp_path)
    assert code == 0, out
    assert "total: 0 finding" in out


def test_exit_code_one_with_findings_and_totals(tmp_path):
    fx.lay_out(tmp_path)
    code, out, _ = run("--racine", tmp_path, "--famille", "F2")
    assert code == 1
    assert "total F2 (banned formula)" in out and "F1" not in out.split("texts read")[1]


def test_exit_code_two_on_usage_error(tmp_path):
    fx.lay_out(tmp_path, charte=None)
    assert run("--racine", tmp_path)[0] == 2                       # no charter, F3 not skipped in silence
    assert run("--racine", tmp_path, "--sans-termes")[0] == 1
    assert run("--racine", tmp_path / "absent")[0] == 2
    assert run("--racine", tmp_path, "--perimetre", "tout")[0] == 2


def test_motifs_mode_counts_each_perimeter(tmp_path):
    fx.lay_out(tmp_path)
    code, out, _ = run("--racine", tmp_path, "--motifs", "--json", "--exemples", "2")
    data = json.loads(out)
    assert data["motifs"]["F1.compose"]["interface"] == 1 and data["motifs"]["F1.compose"]["guide"] == 1
    assert all(len(m["exemples"]) <= 4 for m in data["motifs"].values())


def test_termes_mode_counts_term_and_variants(tmp_path):
    fx.lay_out(tmp_path)
    code, out, _ = run("--racine", tmp_path, "--termes", "--json")
    rows = {r["terme"]: r for r in json.loads(out)}
    assert code == 0
    assert rows["page vierge"]["formes"]["page blanche"]["emplois"] == 1
    assert rows["panneau"]["formes"]["volet"]["emplois"] >= 2


# ------------------------------------------------------------------------------------------------ recipe 60, point 6
# Step 64, B23 (60/B18): an English text of a script is not read as shown French.
@pytest.mark.parametrize("value", ["The file could not be opened", "The page is not ready yet",
                                   "Could not read the file"])
def test_an_english_text_is_not_read_as_shown_french(value):
    assert not style_fr.is_shown_french(value)


def test_an_english_message_of_a_script_is_not_collected(tmp_path):
    fx.lay_out(tmp_path, js="", html=fx.HTML_SAIN, guide=fx.GUIDE_SAIN)
    (tmp_path / "app" / "static" / "anglais.js").write_bytes(
        b'el.textContent = "The file could not be opened";\nel.title = "Le fichier ne s\'ouvre pas.";\n')
    texts = [u.text for u in style_fr.collect(tmp_path, "interface") if u.fichier == "app/static/anglais.js"]
    assert "Le fichier ne s'ouvre pas." in texts
    assert "The file could not be opened" not in texts
