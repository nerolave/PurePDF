"""Defect B13 of step 60 (validator, round 1): seven mutations of tools/style_fr.py and tools/reecrire_textes.py left
the tests of the step green (tmp/boucle/editeur-pdf-60/t1-validateur/mutations.out). Each test below fails under one
of them, named in its comment:
  R_md_bounded_true          _md_bounded always true: a piece of a longer sentence of the guide would be replaced
  R_markers_entities_ignored an entity dropped from the markers: a new sentence that loses &amp; would be written
  R_markers_u00a0_ignored    \\u00a0 dropped from the markers: a new sentence that loses it would be written
  S_counts_plus_one          the count of texts read off by one
  S_no_selector_skip         a literal handed to a selector or storage call read as a shown text
  S_shown_attr_alt_dropped   the alt attribute of an image no longer read
  S_md_comment_kept          an HTML comment of the guide read as prose
plus three mutations of the same kind that also survived: a comment of the guide over several lines read, a <template>
of the page read, a test comment taken for a literal.
Made-up trees in tmp_path, never the files of the application; no browser, no window.
"""
# reecrire_textes: samples
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
STYLE = TOOLS / "style_fr.py"
REWRITE = TOOLS / "reecrire_textes.py"


def lay(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text.encode("utf-8"))


def rewrite(tmp_path, root, entries):
    table = tmp_path / "table.json"
    table.write_bytes(json.dumps(entries, ensure_ascii=False).encode("utf-8"))
    proc = subprocess.run([sys.executable, str(REWRITE), str(table), "--racine", str(root)], capture_output=True,
                          text=True, encoding="utf-8")
    return proc.returncode, proc.stdout + proc.stderr


def survey(root, perimetre):
    proc = subprocess.run([sys.executable, str(STYLE), "--racine", str(root), "--perimetre", perimetre,
                           "--sans-termes", "--json"], capture_output=True, text=True, encoding="utf-8")
    return json.loads(proc.stdout)


def texts(root, perimetre):
    spec = importlib.util.spec_from_file_location("style_fr_e60_b13", STYLE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return [u.text for u in mod.collect(root, perimetre)]


# ------------------------------------------------------------------------------------------------ reecrire_textes.py
def test_a_piece_of_a_longer_sentence_of_the_guide_is_listed_not_replaced(tmp_path):
    # R_md_bounded_true
    root = tmp_path / "depot"
    guide = ("# Aide\n"
             "\n"
             "Pour finir, fermez le volet de droite avant de partir.\n")
    lay(root, {"app/static/a.js": '(function () {\n  el.title = "fermez le volet de droite";\n})();\n',
               "docs/guide.md": guide})
    code, out = rewrite(tmp_path, root, [{"ancienne": "fermez le volet de droite",
                                          "nouvelle": "fermez le panneau de droite"}])
    assert code == 0, out
    assert "ambiguous docs/guide.md:3" in out, out
    assert (root / "docs" / "guide.md").read_bytes().decode("utf-8") == guide


def test_a_new_sentence_that_loses_an_entity_refuses_the_table(tmp_path):
    # R_markers_entities_ignored: the old sentence holds an entity and no tag, so only the entity can refuse it
    root = tmp_path / "depot"
    html = '<!doctype html>\n<p>Pages &amp; images</p>\n'
    lay(root, {"app/static/index.html": html})
    code, out = rewrite(tmp_path, root, [{"ancienne": "Pages &amp; images", "nouvelle": "Pages et images"}])
    assert code == 1 and "loses &amp;" in out, out
    assert (root / "app" / "static" / "index.html").read_bytes().decode("utf-8") == html


def test_a_new_sentence_that_loses_a_no_break_escape_refuses_the_table(tmp_path):
    # R_markers_u00a0_ignored
    root = tmp_path / "depot"
    js = '(function () {\n  el.title = "Zoom\\u00a0: 100 %";\n})();\n'
    lay(root, {"app/static/a.js": js})
    code, out = rewrite(tmp_path, root, [{"ancienne": "Zoom\\u00a0: 100 %", "nouvelle": "Zoom : 100 %"}])
    assert code == 1 and "loses \\u00a0" in out, out
    assert (root / "app" / "static" / "a.js").read_bytes().decode("utf-8") == js


def test_a_comment_of_a_test_is_not_a_citation(tmp_path):
    # R_py_comment_not_skipped: the quotes of a comment would be read as a literal, and the comment rewritten
    root = tmp_path / "depot"
    lay(root, {"app/static/a.js": '(function () {\n  el.title = "Aucun essai ouvert";\n})();\n',
               "tests/test_essai.py": "# the title said \"Aucun essai ouvert\" before step 12\n"
                                      "def test_title(el):\n"
                                      "    assert el.title == \"Aucun essai ouvert\"\n"})
    code, out = rewrite(tmp_path, root, [{"ancienne": "Aucun essai ouvert", "nouvelle": "Aucun essai"}])
    assert code == 0 and "test changed tests/test_essai.py:3" in out, out
    assert "test changed tests/test_essai.py:1" not in out, out
    first = (root / "tests" / "test_essai.py").read_bytes().decode("utf-8").splitlines()[0]
    assert first == "# the title said \"Aucun essai ouvert\" before step 12", first


# ------------------------------------------------------------------------------------------------ style_fr.py
def test_the_count_of_texts_read_is_exact(tmp_path):
    # S_counts_plus_one
    lay(tmp_path, {"app/static/index.html": "<!doctype html>\n<p>Ouvrir le fichier</p>\n<p>Fermer la page</p>\n"})
    data = survey(tmp_path, "interface")
    assert data["textes_lus"] == {"interface": 2}, data["textes_lus"]


def test_a_literal_handed_to_a_storage_call_is_not_read(tmp_path):
    # S_no_selector_skip: the key reads as French, only the call before it says it is code
    lay(tmp_path, {"app/static/a.js": '(function () {\n'
                                      '  const last = localStorage.getItem("Dernier fichier ouvert");\n'
                                      '  el.title = "Ouvrir le fichier";\n'
                                      '})();\n'})
    read = texts(tmp_path, "interface")
    assert "Ouvrir le fichier" in read
    assert "Dernier fichier ouvert" not in read, read


def test_the_alt_text_of_an_image_is_read_and_a_template_is_not(tmp_path):
    # S_shown_attr_alt_dropped, and a <template> of the page read
    lay(tmp_path, {"app/static/index.html": '<!doctype html>\n<img src="a.png" alt="Aperçu de la page">\n'
                                            '<template><p>Le texte du modèle caché</p></template>\n'})
    read = texts(tmp_path, "interface")
    assert "Aperçu de la page" in read, read
    assert "Le texte du modèle caché" not in read, read


def test_html_comments_of_the_guide_are_not_read(tmp_path):
    # S_md_comment_kept (comment on one line) and a comment over several lines
    lay(tmp_path, {"docs/guide.md": "# Aide\n"
                                    "\n"
                                    "Une phrase du guide. <!-- étape 3 -> note interne du rédacteur -->\n"
                                    "\n"
                                    "<!--\n"
                                    "Une autre note interne du rédacteur.\n"
                                    "-->\n"
                                    "\n"
                                    "La fin du guide.\n"})
    read = texts(tmp_path, "guide")
    assert "Une phrase du guide." in read and "La fin du guide." in read, read
    assert not any("note interne" in t for t in read), read
