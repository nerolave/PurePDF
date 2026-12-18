"""Step 68, B13 (recipe point 10).

The section of the form in docs/guide.md still said « Le JavaScript d'un PDF (calculs automatiques,
contrôles de saisie) n'est jamais exécuté » and that a computed total stays to fill by hand, against
the section « Le JavaScript d'un PDF » of the step: the JavaScript stays blocked until the user
allows it, and blocked, the Editor computes the usual calculations itself. The passage now points to
the banner and to that section. The list « Toujours bloqué » of « Détails » (app/static/javascript.js)
names the printing asked by the PDF, as the guide does, since the runtime refuses it.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "guide.md"
GUIDES = sorted((ROOT / "docs").glob("*guide.md"))


def _flat(text: str) -> str:
    return " ".join(text.replace(" ", " ").split())


def test_no_guide_says_the_javascript_is_never_run():
    for guide in GUIDES:
        text = _flat(guide.read_text(encoding="utf-8"))
        assert "n'est jamais exécuté" not in text, guide.name
        assert "reste à remplir à la main" not in text, guide.name


def test_the_form_section_points_to_the_banner_and_the_javascript_section():
    text = _flat(GUIDE.read_text(encoding="utf-8"))
    form = text[text.index("Un bouton du PDF (« Envoyer », « Imprimer »…)"):text.index("### Corriger le texte")]
    assert "bandeau" in form, form
    assert "« Le JavaScript d'un PDF »" in form, form
    assert "### Le JavaScript d'un PDF" in text


def test_the_details_list_names_the_printing_as_the_guide():
    guide = _flat(GUIDE.read_text(encoding="utf-8"))
    assert "l'impression demandée par le PDF" in guide
    script = (ROOT / "app" / "static" / "javascript.js").read_text(encoding="utf-8")
    start = script.index('"js-always"')
    always = script[start:script.index(");", start)]
    assert "impression demandée par le PDF" in always, always
