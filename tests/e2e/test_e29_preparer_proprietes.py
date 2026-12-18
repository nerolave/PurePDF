"""Step 29 from the page: the panel of the properties of « Préparer », then « Remplir », the
file saved and Microsoft Edge (recette 29, points 13 to 20).

The page is driven as a user does: a field created by a type of the bar, its properties
typed (validated by Entrée or by leaving the field) or chosen (a box, a list, a colour), then
« Remplir », « Enregistrer sous » and the file opened again. Each effect is read on the page
and by GET /api/formprep/fields (or /api/overlay/fields for the values), and the saved file
by PyMuPDF. With EDITOR_TEST_EDGE=1 the saved file is shown by Microsoft Edge (model:
test_saved_file_shown_by_edge_at_the_last_place of tests/e2e/test_e19_texte_reeditable.py).
Captures go to EDITEUR_PDF_CAPTURES, by default a folder captures of the temporary folder.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
LAYER = "#formprep-layer"
PROPS = "#panel-form .e29-props"


# ---- helpers (the same as test_e29_preparer_gestes.py) -----------------------------------------

def _captures(tmp_path) -> Path:
    folder = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _open(page, ui, data, name="e29.pdf", pages=1):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)


def _mode(page, name):
    return page.locator(MODE).get_by_role("button", name=name, exact=True)


def _prepare(page, ui):
    ui.open_task(page, "Formulaire")
    _mode(page, "Préparer").click()
    expect(_mode(page, "Préparer")).to_have_attribute("aria-pressed", "true")


def _type(page, label):
    return page.locator(TYPES).get_by_role("button", name=label, exact=True)


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")


def _named(page, name):
    return [f for f in _fields(page)["fields"] if f["name"] == name]


def _one(page, name):
    found = _named(page, name)
    assert len(found) == 1, (name, [f["name"] for f in _fields(page)["fields"]])
    return found[0]


def _values(page):
    return {f["name"]: f for f in page.evaluate("Editor.api('/api/overlay/fields')")["fields"]}


def _box(page, name):
    return page.locator(f'{LAYER} .e29-field[data-name="{name}"]')


def _where(page, name):
    """The place of the box of a field on the screen, once drawn (the layer is rebuilt after each change)."""
    box = _box(page, name)
    for _ in range(50):
        expect(box).to_be_visible()
        shown = box.bounding_box()
        if shown:
            return shown
        page.wait_for_timeout(100)
    raise RuntimeError(f"the box of {name} is never placed on the screen")


def _doc(page):
    return page.evaluate("Editor.state.doc")


def _scale(page):
    width = _doc(page)["pages"][page.evaluate("Editor.state.page")]["width"]
    return page.locator("#page-image").bounding_box()["width"] / width


def _at(page, x, y):
    s = _scale(page)
    box = page.locator("#page-image").bounding_box()
    view = page.locator("#viewer").bounding_box()
    sy = box["y"] + y * s
    if sy < view["y"] + 40 or sy > view["y"] + view["height"] - 90:
        page.evaluate("(d) => { document.getElementById('viewer').scrollTop += d; }",
                      sy - (view["y"] + view["height"] / 2))
        page.wait_for_timeout(250)
        box = page.locator("#page-image").bounding_box()
    return box["x"] + x * s, box["y"] + y * s


def _revision(page):
    """The revision of the document as the server says it (the page may not have refreshed yet)."""
    return page.evaluate("Editor.api('/api/document').then(d => d.revision)")


def _wait_count(page, count):
    page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then(d => d.fields.length === n)", arg=count)


def _wait_label(page, label, which="undo"):
    page.wait_for_function("([l, w]) => Editor.state.doc && Editor.state.doc[w + '_label'] === l", arg=[label, which])


def _create_at(page, label, x, y):
    before = len(_fields(page)["fields"])
    _type(page, label).click()
    page.mouse.click(*_at(page, x, y))
    _wait_count(page, before + 1)


def _prop(page, label):
    return page.locator(PROPS).get_by_label(label, exact=True)


def _type_in(page, label, text):
    """Types `text` in the property `label` as a user does, then validates by Entrée."""
    field = _prop(page, label)
    field.click()
    field.press("Control+a")
    page.keyboard.type(text)
    page.keyboard.press("Enter")


def _headings(page):
    return [t.strip() for t in page.locator(f"{PROPS} h3").all_inner_texts()]


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def _error(page):
    return page.locator("#messages .message.error").last


def _set_theme(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
        expect(page.locator("html")).to_have_attribute("data-theme", theme)


def _clip(box, margin=10):
    return {"x": box["x"] - margin, "y": box["y"] - margin,
            "width": box["width"] + 2 * margin, "height": box["height"] + 2 * margin}


# ---- point 13: the sections, and what the panel says --------------------------------------------

def test_the_panel_says_how_to_create_then_shows_the_sections_of_each_type(page, ui, tmp_path):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    expect(page.locator(PROPS)).to_contain_text("Choisissez un type dans la barre, puis cliquez sur la page")
    # step 30 (recette 30, points 9 and 12): a text field gains Format, every field « Créer des copies »
    copies = "Créer des copies"
    expected = {"Texte": ["Général", "Apparence", "Texte", "Format", copies],
                "Case à cocher": ["Général", "Apparence", "Case", copies],
                "Bouton radio": ["Général", "Apparence", "Bouton radio", copies],
                "Liste déroulante": ["Général", "Apparence", "Choix", copies],
                "Liste": ["Général", "Apparence", "Choix", copies]}
    for i, (label, headings) in enumerate(expected.items()):
        page.keyboard.press("Escape")
        _create_at(page, label, 60, 100 + 90 * i)
        expect(page.locator(f"{PROPS} h3")).to_have_count(len(headings))
        assert _headings(page) == [h.upper() for h in headings] or _headings(page) == headings, _headings(page)
    for label in ("Nom", "Info-bulle", "Obligatoire", "Lecture seule", "Police", "Taille", "Automatique",
                  "Couleur du texte", "Bordure", "Aucune", "Fond", "Aucun"):
        expect(_prop(page, label)).to_have_count(1)
    # the chosen field and the panel, in both themes
    folder = _captures(tmp_path)
    _box(page, "Texte1").click()
    for theme in ("clair", "sombre"):
        _set_theme(page, theme)
        page.screenshot(path=str(folder / f"e29-champ-choisi-{theme}.png"), clip=_clip(_where(page, "Texte1"), 24))
        page.locator("#side").screenshot(path=str(folder / f"e29-panneau-{theme}.png"))
        heading = page.locator(f"{PROPS} h3").first
        assert heading.evaluate("h => getComputedStyle(h).color") != page.locator("#side").evaluate(
            "s => getComputedStyle(s).backgroundColor")


def test_general_and_appearance_each_one_step_seen_at_once(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Texte", 100, 150)
    _type_in(page, "Nom", "Prenom")
    _wait_label(page, "Renommer le champ Texte1")
    expect(_box(page, "Prenom").locator(".e29-name")).to_have_text("Prenom")
    expect(_prop(page, "Nom")).to_have_value("Prenom")
    revision = _revision(page)
    tip = _prop(page, "Info-bulle")
    tip.click()
    page.keyboard.type("Votre prénom")
    page.wait_for_timeout(200)
    assert _revision(page) == revision  # never one write per key
    page.keyboard.press("Tab")  # leaving the field validates it
    _wait_label(page, "Modifier le champ Prenom")
    assert _revision(page) == revision + 1
    _prop(page, "Obligatoire").check()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.required)")
    _prop(page, "Lecture seule").check()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.readonly)")
    _prop(page, "Police").select_option("Times")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.font === 'Times')")
    _prop(page, "Automatique").uncheck()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.size === 12)")
    _type_in(page, "Taille", "14")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.size === 14)")
    _prop(page, "Couleur du texte").fill("#c81e1e")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.color === '#c81e1e')")
    _prop(page, "Aucune").check()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.border_color === null)")
    expect(_prop(page, "Aucune")).to_be_checked()
    # the fill seen at once on the page: yellow pixels inside the frame of the field
    shot = page.screenshot(clip=_clip(_where(page, "Prenom"), 0))
    pix = pymupdf.Pixmap(shot)
    assert _yellow(pix) == 0
    revision = _revision(page)
    _prop(page, "Fond").fill("#ffee00")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.fill_color === '#ffee00')")
    page.wait_for_function("(r) => Editor.state.doc.revision > r && document.getElementById('page-image').complete", arg=revision)
    page.wait_for_timeout(300)
    pix = pymupdf.Pixmap(page.screenshot(clip=_clip(_where(page, "Prenom"), 0)))
    assert _yellow(pix) > pix.width * pix.height * 0.4
    props = _one(page, "Prenom")["props"]
    assert props["tooltip"] == "Votre prénom" and props["required"] and props["readonly"]
    assert props["font"] == "Times" and props["size"] == 14 and props["color"] == "#c81e1e"


def _yellow(pix):
    data, n = pix.samples, pix.n
    return sum(1 for i in range(0, len(data), n) if data[i] > 220 and data[i + 1] > 200 and data[i + 2] < 110)


# ---- point 14: names refused ----------------------------------------------------------------------

@pytest.mark.parametrize("typed, said", [
    ("", "Donnez un nom au champ."),
    ("a.b", "Un nom de champ ne contient pas de point. Choisissez un nom sans point."),
    ("Case1", "Un autre champ porte déjà ce nom. Choisissez un autre nom."),
])
def test_a_refused_name_says_what_to_do_and_keeps_the_old_one(page, ui, typed, said):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Case à cocher", 300, 150)
    page.keyboard.press("Escape")
    _create_at(page, "Texte", 100, 150)
    revision = _revision(page)
    name = _prop(page, "Nom")
    name.click()
    name.press("Control+a")
    if typed:
        page.keyboard.type(typed)
    else:
        page.keyboard.press("Backspace")
    page.keyboard.press("Enter")
    expect(_error(page)).to_have_text(said)
    expect(_prop(page, "Nom")).to_have_value("Texte1")
    assert _one(page, "Texte1")["kind"] == "text" and _revision(page) == revision


# ---- point 15: Texte -------------------------------------------------------------------------------

def test_text_properties_hold_in_remplir_and_in_the_file(page, ui, tmp_path):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Texte", 100, 150)
    _prop(page, "Plusieurs lignes").check()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.multiline)")
    _type_in(page, "Nombre maximal de caractères (vide pour aucun)", "10")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.maxlen === 10)")
    _type_in(page, "Valeur par défaut", "Bonjour")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.default === 'Bonjour')")
    page.keyboard.press("Escape")
    _create_at(page, "Texte", 100, 300)
    _prop(page, "Lecture seule").check()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields.some(f => f.props.readonly))")
    # « Remplir »: several lines, the maximum length held, the default shown, read only kept
    _mode(page, "Remplir").click()
    control = page.locator('#form-layer [aria-label="Texte1"]')
    expect(control).to_have_value("Bonjour")
    assert control.evaluate("c => [c.tagName, c.maxLength]") == ["TEXTAREA", 10]
    expect(page.locator('#form-layer [aria-label="Texte2"]')).to_be_disabled()
    expect(page.locator("#panel-form .e03-form").get_by_role("textbox", name="Texte1")).to_have_value("Bonjour")
    control.fill("Un texte bien trop long")
    page.keyboard.press("Tab")
    page.wait_for_function("() => Editor.api('/api/overlay/fields').then(d => d.fields[0].value.length <= 10)")
    target = tmp_path / "texte.pdf"
    _save_as(page, target)
    doc = pymupdf.open(target)
    w = {x.field_name: x for x in doc[0].widgets()}["Texte1"]
    assert w.field_flags & pymupdf.PDF_TX_FIELD_IS_MULTILINE
    assert w.text_maxlen == 10
    # /DV sits on the field, the widget itself or its /Parent
    held = doc.xref_get_key(w.xref, "DV")[1]
    if held == "null":
        held = doc.xref_get_key(int(doc.xref_get_key(w.xref, "Parent")[1].split()[0]), "DV")[1]
    assert "Bonjour" in held


# ---- point 16: Case and Bouton radio ---------------------------------------------------------------

def test_box_and_radio_export_default_and_groups_exclusive_in_remplir(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Case à cocher", 100, 100)
    expect(_prop(page, "Valeur exportée")).to_have_value("Oui")
    _type_in(page, "Valeur exportée", "Accepte")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.export === 'Accepte')")
    _prop(page, "Cochée par défaut").check()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.default_on)")
    page.keyboard.press("Escape")
    # a radio button then two more while one is chosen: one group, Choix1 to Choix3
    _create_at(page, "Bouton radio", 100, 200)
    _create_at(page, "Bouton radio", 140, 200)
    _create_at(page, "Bouton radio", 180, 200)
    radios = _named(page, "Radio1")
    assert len(radios) == 3 and sorted(f["props"]["export"] for f in radios) == ["Choix1", "Choix2", "Choix3"]
    # chosen none: a new radio opens a group of its own
    _box(page, "Radio1").first.click()
    page.keyboard.press("Escape")
    _create_at(page, "Bouton radio", 100, 300)
    assert len(_named(page, "Radio2")) == 1
    # Groupe: Radio2 joins Radio1, then one of them leaves for a new group
    group = _prop(page, "Groupe")
    # the panel fills the list after the creation is answered: wait for it (closure of step 45,
    # 2026-11-28: read at once, the list was empty once in a whole suite)
    expect(group.locator("option")).to_have_text(["Radio2", "Radio1", "Nouveau groupe"])
    group.select_option("Radio1")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields.filter(f => f.name === 'Radio1').length === 4)")
    _prop(page, "Groupe").select_option("Nouveau groupe")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields.filter(f => f.name === 'Radio1').length === 3)")
    _prop(page, "Coché par défaut").check()
    # « Remplir »: a single radio button of a group is chosen at a time
    _mode(page, "Remplir").click()
    radios = page.locator('#form-layer input[type=radio][aria-label^="Radio1\u00a0: "]')
    expect(radios).to_have_count(3)
    radios.nth(0).check()
    page.wait_for_function("() => Editor.api('/api/overlay/fields').then(d => d.fields.some(f => f.name === 'Radio1' && f.value))")
    radios.nth(2).check()
    page.wait_for_function("""() => Editor.api('/api/overlay/fields').then(d => {
        const on = d.fields.filter(f => f.name === 'Radio1' && f.value); return on.length === 1 && on[0].on_state === 'Choix3'; })""")
    expect(radios.nth(0)).not_to_be_checked()
    box = page.locator('#form-layer input[type=checkbox][aria-label="Case1"]')
    box.check()
    page.wait_for_function("() => Editor.api('/api/overlay/fields').then(d => d.fields.some(f => f.name === 'Case1' && f.value))")


# ---- point 17: the choices --------------------------------------------------------------------------

def test_choices_added_renamed_moved_deleted_default_and_free_entry(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Liste déroulante", 100, 100)
    labels = lambda: [c["label"] for c in _one(page, "Deroulante1")["props"]["choices"]]  # noqa: E731
    new = _prop(page, "Nouveau choix")
    for i, text in enumerate(("Rouge", "Vert", "Bleu")):
        _prop(page, "Nouveau choix").fill(text)
        if i == 1:
            page.locator(PROPS).get_by_role("button", name="Ajouter").click()
        else:
            _prop(page, "Nouveau choix").press("Enter")
        page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices.length === n)", arg=i + 1)
        expect(page.locator(f"{PROPS} .e29-choice")).to_have_count(i + 1)
    assert labels() == ["Rouge", "Vert", "Bleu"]
    _type_in(page, "Choix 2", "Jaune")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices[1].label === 'Jaune')")
    page.locator(PROPS).get_by_role("button", name="Monter : Bleu").click()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices[1].label === 'Bleu')")
    page.locator(PROPS).get_by_role("button", name="Supprimer : Rouge").click()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices.length === 2)")
    assert labels() == ["Bleu", "Jaune"]
    page.locator(PROPS).get_by_role("button", name="Descendre : Bleu").click()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices[0].label === 'Jaune')")
    _prop(page, "Choix par défaut").select_option(label="Bleu")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.default === 'Bleu')")
    _prop(page, "Saisie libre permise").check()
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.editable)")
    # an empty choice, a choice twice: refused, the list kept
    revision = _revision(page)
    _prop(page, "Nouveau choix").fill("")
    page.locator(PROPS).get_by_role("button", name="Ajouter").click()
    expect(_error(page)).to_have_text("Un choix ne peut pas être vide. Écrivez son texte ou supprimez-le.")
    _prop(page, "Nouveau choix").fill("Bleu")
    page.locator(PROPS).get_by_role("button", name="Ajouter").click()
    expect(_error(page)).to_have_text("Deux choix sont identiques. Renommez ou supprimez le choix en double.")
    assert labels() == ["Jaune", "Bleu"] and _revision(page) == revision
    del new
    # « Remplir »: the choices proposed in their order, a free value accepted
    _mode(page, "Remplir").click()
    combo = page.locator('#form-layer [aria-label="Deroulante1"]')
    options = page.locator("#form-layer datalist option")
    assert [o.get_attribute("value") for o in options.all()] == ["Jaune", "Bleu"]
    combo.fill("Violet")
    page.keyboard.press("Enter")
    page.wait_for_function("() => Editor.api('/api/overlay/fields').then(d => d.fields[0].value === 'Violet')")


def test_a_list_box_shows_its_choices_in_remplir(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Liste", 100, 100)
    for i, text in enumerate(("Un", "Deux")):
        _prop(page, "Nouveau choix").fill(text)
        _prop(page, "Nouveau choix").press("Enter")
        page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices.length === n)", arg=i + 1)
        expect(page.locator(f"{PROPS} .e29-choice")).to_have_count(i + 1)
    _mode(page, "Remplir").click()
    select = page.locator('#form-layer select[aria-label="Liste1"]')
    expect(select.locator("option")).to_have_count(2)
    assert select.locator("option").all_inner_texts() == ["Un", "Deux"]
    select.select_option("Deux")
    page.wait_for_function("() => Editor.api('/api/overlay/fields').then(d => d.fields[0].value === 'Deux')")


# ---- points 19 and 20: saved, opened again ------------------------------------------------------------

def _make_all(page):
    """The five types on the page of content_pdf, with some properties set."""
    _create_at(page, "Texte", 300, 300)
    _type_in(page, "Info-bulle", "Ville de naissance")
    _wait_label(page, "Modifier le champ Texte1")
    page.keyboard.press("Escape")
    _create_at(page, "Case à cocher", 300, 360)
    page.keyboard.press("Escape")
    _create_at(page, "Bouton radio", 300, 400)
    _create_at(page, "Bouton radio", 340, 400)
    page.keyboard.press("Escape")
    _create_at(page, "Liste déroulante", 300, 450)
    _prop(page, "Nouveau choix").fill("Lyon")
    _prop(page, "Nouveau choix").press("Enter")
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields.some(f => f.kind === 'combobox' && f.props.choices.length === 1))")
    page.keyboard.press("Escape")
    _create_at(page, "Liste", 300, 500)


def _shape(fields):
    return sorted((f["kind"], f["name"], f["page"], tuple(round(v) for v in f["rect"]),
                   tuple(sorted((k, str(v)) for k, v in (f["props"] or {}).items()))) for f in fields)


def test_saved_then_opened_again_every_field_comes_back_and_the_content_stays(page, ui, tmp_path):
    _open(page, ui, e29_pdfs.content_pdf())
    _prepare(page, ui)
    _make_all(page)
    before = _fields(page)["fields"]
    assert len(before) == 7  # ville, Texte1, Case1, two radio buttons, Deroulante1, Liste1
    target = tmp_path / "prepare.pdf"
    _save_as(page, target)
    _open(page, ui, e29_pdfs.no_field_pdf(), name="autre.pdf")
    _open(page, ui, target.read_bytes(), name="prepare.pdf")
    _prepare(page, ui)
    after = _fields(page)["fields"]
    assert _shape(after) == _shape(before)
    assert _values(page)["ville"]["value"] == "Lyon"
    expect(page.locator(f"{LAYER} .e29-field")).to_have_count(7)
    # the structure read by PyMuPDF: every field in /AcroForm /Fields, every widget with an /AP
    doc = pymupdf.open(target)
    kind, value = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")
    assert kind == "array", (kind, value)
    roots = [int(x) for x in re.findall(r"(\d+) 0 R", value)]
    names = set()
    for xref in roots:
        t = doc.xref_get_key(xref, "T")
        if t[0] == "string":
            names.add(t[1])
    assert {"ville", "Texte1", "Case1", "Radio1", "Deroulante1", "Liste1"} <= names, names
    for w in doc[0].widgets():
        assert doc.xref_get_key(w.xref, "AP")[0] == "dict", w.field_name
    # the rest of the content, as before
    assert e29_pdfs.CONTENT_TEXT in doc[0].get_text()
    images = doc[0].get_image_info()
    assert len(images) == 1 and pymupdf.Rect(images[0]["bbox"]).intersects(pymupdf.Rect(e29_pdfs.PNG_RECT))


@pytest.mark.skipif(os.environ.get("EDITOR_TEST_EDGE") != "1",
                    reason="Microsoft Edge shows the saved file only with EDITOR_TEST_EDGE=1")
def test_saved_fields_shown_filled_and_exclusive_in_edge(page, ui, tmp_path, browser, chromium_launcher):
    """What this proves: Edge draws each field created (pixels darker than the white sheet inside
    each rectangle), takes text typed in a text field (more dark pixels in it after typing), and
    keeps a radio group exclusive (after a click on the second button, the dark pixels of the first
    go back to their count before any click). What it does not prove: the look of the field in
    Acrobat (not on the station), nor the values read back by Edge, which only shows them."""
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Texte", 100, 200)
    page.keyboard.press("Escape")
    _create_at(page, "Case à cocher", 100, 260)
    page.keyboard.press("Escape")
    _create_at(page, "Bouton radio", 100, 320)
    _create_at(page, "Bouton radio", 160, 320)
    fields = _fields(page)["fields"]
    target = tmp_path / "e29-edge.pdf"
    _save_as(page, target)
    edge = chromium_launcher(browser.browser_type, channel="msedge", headless=True)
    try:
        tab = edge.new_page(viewport={"width": 1280, "height": 900})
        tab.goto(target.as_uri())
        tab.wait_for_timeout(3000)
        folder = _captures(tmp_path)
        shot = tab.screenshot(path=str(folder / "e29-edge-1.png"))
        frame = _sheet(shot, pymupdf.open(target)[0].rect.width)
        rects = {f["name"] + ":" + f["props"].get("export", ""): f["rect"] for f in fields}
        zones = {k: _zone(frame, r) for k, r in rects.items()}
        for key, zone in zones.items():
            assert _dark(shot, zone) > 5, (key, zone)  # each field drawn (its border at least)
        text = zones[next(k for k in zones if k.startswith("Texte1"))]
        empty = _dark(shot, text)
        tab.mouse.click((text[0] + text[2]) / 2, (text[1] + text[3]) / 2)
        tab.keyboard.type("Edge remplit")
        tab.wait_for_timeout(500)
        typed = tab.screenshot(path=str(folder / "e29-edge-2.png"))
        assert _dark(typed, text) > empty + 30
        first = zones[next(k for k in zones if k.endswith(":Choix1"))]
        second = zones[next(k for k in zones if k.endswith(":Choix2"))]
        before = _dark(typed, first)
        tab.mouse.click((first[0] + first[2]) / 2, (first[1] + first[3]) / 2)
        tab.wait_for_timeout(400)
        one = tab.screenshot(path=str(folder / "e29-edge-3.png"))
        assert _dark(one, first) > before + 3
        tab.mouse.click((second[0] + second[2]) / 2, (second[1] + second[3]) / 2)
        tab.wait_for_timeout(400)
        two = tab.screenshot(path=str(folder / "e29-edge-4.png"))
        assert _dark(two, second) > _dark(one, second) + 3
        assert _dark(two, first) <= before + 2  # the first button let go: one chosen at a time
    finally:
        edge.close()


def _sheet(shot, page_width):
    """Left, top and scale of the sheet Edge shows (a white run across the middle row)."""
    pix = pymupdf.Pixmap(shot)
    data, n, w, h = pix.samples, pix.n, pix.width, pix.height

    def white(x, y):
        i = (y * w + x) * n
        return data[i] > 250 and data[i + 1] > 250 and data[i + 2] > 250

    row = [x for x in range(w) if white(x, h // 2)]
    left, right = row[0], row[-1]
    top = next(y for y in range(h) if white(left + 2, y) and not white(left - 3, y))
    return left, top, (right - left + 1) / page_width


def _zone(frame, rect):
    left, top, s = frame
    return (left + rect[0] * s, top + rect[1] * s, left + rect[2] * s, top + rect[3] * s)


def _dark(shot, zone):
    pix = pymupdf.Pixmap(shot)
    data, n, w = pix.samples, pix.n, pix.width
    count = 0
    for y in range(int(zone[1]) - 2, int(zone[3]) + 3):
        for x in range(int(zone[0]) - 2, int(zone[2]) + 3):
            i = (y * w + x) * n
            if data[i] + data[i + 1] + data[i + 2] < 450:
                count += 1
    return count
