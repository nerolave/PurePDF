"""Made-up texts for the tests of step 60 (tools/style_fr.py and tools/reecrire_textes.py).

Every text here is fabricated for the tests: none is read from the files of the application. lay_out() writes a small
tree shaped like the repository (app/static, docs, tests) under a temporary folder.
"""
from pathlib import Path

# The table of terms of a made-up charter: "panneau" proposed, "volet" a variant to report, "volet roulant" an
# exception that protects its own occurrence only.
CHARTE = """# Charte d'essai

<!-- termes:debut -->
| Notion | Terme proposé | Variantes | Exceptions | Raison |
| --- | --- | --- | --- | --- |
| zone de droite | panneau | volet ; volets | volet roulant | essai |
| page sans contenu | page vierge | page blanche | aucune | essai |
<!-- termes:fin -->
"""

# A clean page: nothing to report in it.
HTML_SAIN = """<!doctype html>
<html lang="fr">
<body>
<button type="button" title="Ouvrir un document">Ouvrir</button>
<p>Aucun document ouvert.</p>
</body>
</html>
"""

# A page with findings, one per line that the tests read back by its number.
HTML_FAUTIF = """<!doctype html>
<html lang="fr">
<head><title>Essai</title></head>
<body>
<button type="button" title="Enregistrer Sous">Enregistrer</button>
<p>Le fichier est enregistré avec succès.</p>
<p>Déposez le ici, puis fermez le volet.</p>
<input type="button" value="Veuillez patienter">
<script>var x = "Rien n'a été fait ici.";</script>
<svg><title>Ci dessous, une icône</title></svg>
</body>
</html>
"""

# A script: what is shown and what is code.
JS_SAIN = r"""// « Ouvrir » is cited in a comment, never read: ci dessous, Rien n'a été fait.
/* A block comment: veuillez noter, avec succès. */
(function () {
  const sel = document.querySelector('[title="Zoom arrière"]');
  console.log("Échec du chargement : rien n'a été fait");
  fetch("/api/pages");
  const map = { "Fermer le volet": 1 };
  const css = `.e60-x { color: red; } /* le panneau « Options » */ .e60-y { width: 50%; }`;
  if (e.key === "Escape") throw new Error("File not found: missing part");
  const re = /ci dessous/;
  el.textContent = "Le journal s'ouvre dans le Bloc-notes.";
  el.title = "Ajustez le zoom d'un geste.";
  el.textContent = "Ce nom de fichier est refusé : retirez les caractères < > : \" | ? * puis réessayez.";
  el.textContent = "Rien n'est écrit avant « Valider ».";
  el.textContent = "Le message dit « Rien n'a été appliqué : la page : illisible. »";
  el.textContent = "Son compte s'affiche (« ×5 ») à côté.";
  el.textContent = "Choisissez le fichier puis validez.";
  el.textContent = "Ce fichier peut être fermé par un autre programme.";
  el.textContent = "Seule exception, voulue.";
  el.textContent = "Mode 0 pour Automatique";
  el.textContent = "Réunion à 13:30 dans le volet roulant.";
})();
"""

JS_FAUTIF = r"""(function () {
  el.textContent = "Le moteur s'est arrêté.";
  el.textContent = "Valeur invalide.";
  el.textContent = "La taille se calcule à l'ouverture.";
  el.textContent = "Environ ~3 pages à 50% de leur taille.";
  el.textContent = "Chargement...";
  el.textContent = "Fichier de 12 MB.";
  el.textContent = "Ouvrir — puis fermer.";
  el.textContent = "Erreur: le fichier manque.";
  el.title = "À Propos";
  el.textContent = 'Cliquez sur "Ouvrir" en haut.';
  el.textContent = "Ce fichier est peut être ouvert ailleurs.";
  el.textContent = "Une erreur est survenue.";
  el.textContent = "Le document " + doc.name +
    " a changé : la page : refusée.";
  el.textContent = `Les ${n} pages se lisent
    dans le volet de gauche.`;
  el.textContent = "Créez une page blanche, c'est à dire vide.";
})();
"""

GUIDE = """# Guide d'essai

Une phrase saine du guide.
La deuxième phrase est rien n'a été fait
mais coupée.

```
Rien n'a été fait dans un bloc de code.
```

* Un élément de liste qui dit ci dessous, sans `code ci dessous` lu.

| Colonne | Valeur |
| --- | --- |
| Erreur: cellule | ok |
"""

GUIDE_SAIN = """# Guide sain

Ouvrez un PDF avec le bouton « Ouvrir ».
"""


def write(path, text, crlf=False, bom=False):
    """Write text as bytes, with CRLF or LF line endings and an optional BOM."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + data.encode("utf-8"))
    return path


def lay_out(root, html=HTML_FAUTIF, js=JS_FAUTIF, guide=GUIDE, charte=CHARTE, extra_js=JS_SAIN):
    """A small tree for style_fr.py: app/static/index.html and two scripts, docs/guide.md, docs/charte-redaction.md."""
    root = Path(root)
    write(root / "app" / "static" / "index.html", html)
    write(root / "app" / "static" / "a.js", js)
    if extra_js is not None:
        write(root / "app" / "static" / "b.js", extra_js)
    write(root / "docs" / "guide.md", guide)
    if charte is not None:
        write(root / "docs" / "charte-redaction.md", charte)
    # the engine speaks English and is never read
    write(root / "app" / "engine" / "x.py", 'raise ValueError("ci dessous rien n\'a été fait")\n')
    return root


# ------------------------------------------------------------------------------------------------ reecrire
R_HTML = """<!doctype html>
<html lang="fr">
<body>
<button type="button" title="Fermer la fenêtre d'essai">Fermer la fenêtre d'essai</button>
<p>
  Aucun essai ouvert pour le moment.
</p>
<p>Texte long : Aucun essai ouvert pour le moment. Et la suite.</p>
</body>
</html>
"""

R_JS = r"""(function () {
  el.textContent = "Aucun essai ouvert pour le moment.";
  el.title = 'Le fichier d\'essai est introuvable.';
  el.textContent = `Les ${n} pages d'essai sont prêtes.`;
  el.textContent = "Ligne une\nLigne deux d'essai.";
  el.innerHTML = '<p class="x">Un paragraphe d&#39;essai</p>';
  el.textContent = "Avant : Aucun essai ouvert pour le moment.";
  const re = /Aucun essai ouvert pour le moment\./;
})();
"""

R_JS_AUTRE = """(function () {
  el.textContent = "Aucun essai ouvert pour le moment.";
})();
"""

R_GUIDE = """# Guide d'essai

Première phrase du paragraphe. Une phrase d'essai
assez longue pour passer à la ligne. Dernière phrase.

```
Une phrase d'essai assez longue pour passer à la ligne.
```
"""

R_TEST = '''import re


def test_message():
    assert page.text == "Aucun essai ouvert pour le moment."
    assert "Aucun essai ouvert pour le moment." in page.text


def test_regex():
    assert re.search(r"Aucun essai ouvert pour le moment.", page.text)
    assert re.search("Aucun essai ouvert pour le moment.", page.text)


def test_longer():
    assert page.text == "Etat : Aucun essai ouvert pour le moment. Fin."
'''


def lay_out_rewrite(root, crlf_js=False, crlf_guide=True, bom_html=False, autre=False):
    """A small tree for reecrire_textes.py: one page, one or two scripts, the guide and one test."""
    root = Path(root)
    write(root / "app" / "static" / "index.html", R_HTML, bom=bom_html)
    write(root / "app" / "static" / "a.js", R_JS, crlf=crlf_js)
    if autre:
        write(root / "app" / "static" / "b.js", R_JS_AUTRE)
    write(root / "docs" / "guide.md", R_GUIDE, crlf=crlf_guide)
    write(root / "tests" / "test_essai.py", R_TEST)
    return root
