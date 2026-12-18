"""Step 29 from the page: the fields a PDF already holds, in « Préparer » (recette 29, point 12).

The PDF is tests/fixtures/e29_pdfs.other_software_form(): a form of three pages written as
another software writes it (hierarchical names client.nom and client.prenom, a radio group of
three buttons, a combo box of export values, a field of two widgets on two pages, a signature
field and a push button on a page turned 270 degrees), every value filled. Each field is chosen,
moved, resized, renamed and changed from the page as a user does, and each effect is read by
GET /api/formprep/fields (the list the page reads) and GET /api/overlay/fields (the values of
« Remplir »).
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
LAYER = "#formprep-layer"
PROPS = "#panel-form .e29-props"
PAGE0 = {"client.nom", "client.prenom", "Texte1", "accord", "civilite", "pays", "langue", "reference"}
PAGE1 = {"reference", "remarque"}
PAGE2 = {"signature_client", "imprimer"}


# ---- helpers (the same as test_e29_preparer_gestes.py) -----------------------------------------

def _open(page, ui):
    ui.open_bytes(page, "autre-logiciel.pdf", e29_pdfs.other_software_form())
    ui.wait_open(page, "autre-logiciel.pdf", 3)


def _prepare(page, ui):
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator(MODE).get_by_role("button", name="Préparer", exact=True)).to_have_attribute("aria-pressed", "true")


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _named(page, name):
    found = [f for f in _fields(page) if f["name"] == name]
    assert found, (name, [f["name"] for f in _fields(page)])
    return found


def _values(page):
    """The value of each field as « Remplir » reads it (GET /api/overlay/fields)."""
    return {f["name"]: f["value"] for f in page.evaluate("Editor.api('/api/overlay/fields')")["fields"]}


def _box(page, name):
    return page.locator(f'{LAYER} .e29-field[data-name="{name}"]')


def _where(page, name, nth=0):
    box = _box(page, name).nth(nth)
    for _ in range(50):
        expect(box).to_be_visible()
        shown = box.bounding_box()
        if shown:
            return shown
        page.wait_for_timeout(100)
    raise RuntimeError(f"the box of {name} is never placed on the screen")


def _go(page, number):
    page.locator(f'.thumb[data-page="{number}"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", str(number))


def _scale(page):
    doc = page.evaluate("Editor.state.doc")
    width = doc["pages"][page.evaluate("Editor.state.page")]["width"]
    return page.locator("#page-image").bounding_box()["width"] / width


def _choose(page, name, nth=0):
    """A click on the box of `name`: it is chosen, its panel opens."""
    box = _where(page, name, nth)
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(_box(page, name).nth(nth)).to_have_attribute("aria-pressed", "true")
    expect(page.locator(PROPS)).to_contain_text(f"Champ « {name} »")


def _drag_by(page, name, dx, dy, nth=0, handle=None):
    """Drags the box of `name` (or its handle) by (dx, dy) points of the displayed page."""
    s = _scale(page)
    if handle:
        hb = _box(page, name).nth(nth).locator(f'.e29-h[data-h="{handle}"]').bounding_box()
    else:
        hb = _where(page, name, nth)
    start = (hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0] + dx * s, start[1] + dy * s, steps=8)
    page.mouse.up()


def _wait_label(page, label):
    page.wait_for_function("(l) => Editor.state.doc && Editor.state.doc.undo_label === l", arg=label)


def _prop(page, label):
    return page.locator(PROPS).get_by_label(label, exact=True)


def _type_in(page, label, text):
    field = _prop(page, label)
    field.click()
    field.press("Control+a")
    page.keyboard.type(text)
    page.keyboard.press("Enter")


def _size(rect):
    return round(rect[2] - rect[0], 1), round(rect[3] - rect[1], 1)


# ---- point 12 -----------------------------------------------------------------------------------

def test_every_field_of_the_pdf_is_drawn_and_chosen_on_each_of_its_pages(page, ui):
    _open(page, ui)
    _prepare(page, ui)
    for number, names in ((0, PAGE0), (1, PAGE1), (2, PAGE2)):
        _go(page, number)
        shown = page.locator(f"{LAYER} .e29-field").evaluate_all("els => els.map(e => e.dataset.name)")
        assert set(shown) == names, (number, shown)
        expected = [f for f in _fields(page) if f["page"] == number]
        assert len(shown) == len(expected)
        for name in sorted(names):
            _choose(page, name)
    # the three buttons of the radio group are three boxes of the same field
    _go(page, 0)
    expect(_box(page, "civilite")).to_have_count(3)


def test_a_field_of_the_pdf_moves_resizes_and_is_renamed_keeping_its_value_and_other_properties(page, ui):
    _open(page, ui)
    _prepare(page, ui)
    before = _named(page, "client.nom")[0]
    _choose(page, "client.nom")
    _drag_by(page, "client.nom", 40, 30)
    _wait_label(page, "Déplacer le champ client.nom")
    moved = _named(page, "client.nom")[0]
    assert abs(moved["rect"][0] - before["rect"][0] - 40) < 1.5 and abs(moved["rect"][1] - before["rect"][1] - 30) < 1.5
    _drag_by(page, "client.nom", 30, 10, handle="se")
    _wait_label(page, "Redimensionner le champ client.nom")
    grown = _named(page, "client.nom")[0]
    assert abs(_size(grown["rect"])[0] - _size(before["rect"])[0] - 30) < 1.5
    _type_in(page, "Nom", "nom_client")
    _wait_label(page, "Renommer le champ client.nom")
    renamed = _named(page, "client.nom_client")[0]
    assert renamed["partial"] == "nom_client" and renamed["parent"] == "client"
    expect(_box(page, "client.nom_client")).to_have_attribute("aria-pressed", "true")
    # its value, and every property not touched, are those of the PDF
    assert _values(page)["client.nom_client"] == "Dupont"
    assert renamed["props"] == before["props"], (renamed["props"], before["props"])
    # the other kid of client is left as it was
    assert _values(page)["client.prenom"] == "Jean"
    assert _named(page, "client.prenom")[0]["props"]["maxlen"] == 20


def test_a_property_changed_on_a_combo_box_keeps_its_choices_their_exports_and_its_value(page, ui):
    _open(page, ui)
    _prepare(page, ui)
    before = _named(page, "pays")[0]
    assert [c["export"] for c in before["props"]["choices"]] == ["FR", "BE", "CH"]
    _choose(page, "pays")
    _prop(page, "Obligatoire").check()
    _wait_label(page, "Modifier le champ pays")
    after = _named(page, "pays")[0]
    assert after["props"]["required"] is True
    assert after["props"]["choices"] == before["props"]["choices"]
    assert after["props"]["default"] == before["props"]["default"] == "FR"
    assert _values(page)["pays"] == "BE"
    # the check box of the PDF keeps its export value and its tick
    _choose(page, "accord")
    _type_in(page, "Info-bulle", "J'accepte")
    _wait_label(page, "Modifier le champ accord")
    accord = _named(page, "accord")[0]
    assert accord["props"]["export"] == "Oui" and accord["props"]["tooltip"] == "J'accepte"
    assert _values(page)["accord"] is True


def test_a_signature_and_a_push_button_move_resize_and_go_their_other_properties_are_said_fixed(page, ui):
    _open(page, ui)
    _prepare(page, ui)
    _go(page, 2)
    before = _named(page, "signature_client")[0]
    # Since step 30 (recette 30, points 7 and 22, demand of the human of 2026-11-20) an unsigned
    # signature field has its Général and Apparence: no longer limited, still no Police
    assert before["limited"] is False
    _choose(page, "signature_client")
    expect(_prop(page, "Nom")).to_have_count(1)
    expect(_prop(page, "Info-bulle")).to_have_count(1)
    expect(_prop(page, "Police")).to_have_count(0)
    _drag_by(page, "signature_client", 20, 15)
    _wait_label(page, "Déplacer le champ signature_client")
    assert _named(page, "signature_client")[0]["rect"] != before["rect"]
    _drag_by(page, "signature_client", 20, 10, handle="se")
    _wait_label(page, "Redimensionner le champ signature_client")
    assert _size(_named(page, "signature_client")[0]["rect"]) != _size(before["rect"])
    assert _named(page, "imprimer")[0]["limited"] is True
    _choose(page, "imprimer")
    expect(page.locator(PROPS)).to_contain_text("ne se modifient pas ici")
    expect(_prop(page, "Nom")).to_have_count(0)
    expect(_prop(page, "Info-bulle")).to_have_count(0)
    page.keyboard.press("Delete")
    _wait_label(page, "Supprimer le champ imprimer")
    assert "imprimer" not in {f["name"] for f in _fields(page)}
    expect(_box(page, "imprimer")).to_have_count(0)
    expect(_box(page, "signature_client")).to_have_count(1)


def test_a_field_of_two_widgets_moves_one_widget_and_takes_a_property_for_both(page, ui):
    _open(page, ui)
    _prepare(page, ui)
    widgets = {f["page"]: f for f in _named(page, "reference")}
    assert set(widgets) == {0, 1} and {f["widgets"] for f in widgets.values()} == {2}
    _choose(page, "reference")
    expect(page.locator(PROPS)).to_contain_text("Ce champ a 2 apparences dans le document")
    _drag_by(page, "reference", 30, 20)
    _wait_label(page, "Déplacer le champ reference")
    after = {f["page"]: f for f in _named(page, "reference")}
    assert after[0]["rect"] != widgets[0]["rect"]
    assert after[1]["rect"] == widgets[1]["rect"]
    _prop(page, "Obligatoire").check()
    _wait_label(page, "Modifier le champ reference")
    _type_in(page, "Nom", "ref")
    _wait_label(page, "Renommer le champ reference")
    both = _named(page, "ref")
    assert {f["page"] for f in both} == {0, 1}
    assert all(f["props"]["required"] for f in both)
    assert _values(page)["ref"] == "REF-42"
    _go(page, 1)
    expect(_box(page, "ref")).to_have_count(1)


def test_a_button_of_the_radio_group_of_the_pdf_goes_alone_the_group_keeps_its_choice(page, ui, tmp_path):
    _open(page, ui)
    _prepare(page, ui)
    assert len(_named(page, "civilite")) == 3
    _choose(page, "civilite", nth=2)
    page.keyboard.press("Delete")
    _wait_label(page, "Supprimer le champ civilite")
    left = _named(page, "civilite")
    assert len(left) == 2 and {f["widgets"] for f in left} == {2}
    assert {f["props"]["export"] for f in left} == {"M", "Mme"}
    expect(_box(page, "civilite")).to_have_count(2)
    page.locator(MODE).get_by_role("button", name="Remplir", exact=True).click()
    assert page.evaluate("Editor.api('/api/overlay/fields')")["fields"]
    values = [f for f in page.evaluate("Editor.api('/api/overlay/fields')")["fields"] if f["name"] == "civilite"]
    assert [f["value"] for f in values].count(True) == 1
    # saved, the file says the same
    target = tmp_path / "civilite.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    doc = pymupdf.open(target)
    radios = [w for w in doc[0].widgets() if w.field_name == "civilite"]
    assert len(radios) == 2 and [w.field_value for w in radios] == ["Off", "Mme"]


@pytest.mark.parametrize("name", ["client.prenom", "langue"])
def test_a_field_of_the_pdf_goes_by_suppr_and_comes_back_by_ctrl_z(page, ui, name):
    _open(page, ui)
    _prepare(page, ui)
    before = _named(page, name)[0]
    value = _values(page)[name]
    _choose(page, name)
    page.keyboard.press("Delete")
    _wait_label(page, f"Supprimer le champ {name}")
    assert name not in {f["name"] for f in _fields(page)}
    page.keyboard.press("Control+z")
    page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then(d => d.fields.some(f => f.name === n))", arg=name)
    back = _named(page, name)[0]
    assert back["rect"] == before["rect"] and back["props"] == before["props"]
    assert _values(page)[name] == value
