"""Step 08, points 21 to 24 in Chromium: the form filled on the page (lots D1 and D2).

Point 23 (lot D2): every kind filled on the page, « Enregistrer sous », the
saved file opened again; values read by the API, appearances by the rendering
of the page that the editor shows (dark pixels inside a checked box and a
chosen radio button, none inside an unchecked one).

Each field of the displayed page carries a native control on its rectangle (2 pixels
at most, at 100 % and 200 %, page turned by 90 degrees included), light blue, read
only apart; a click puts the caret in it, Tab and Maj+Tab follow the order of
tabulation; every kind typed on the page is read back through the API; Ctrl+Z and
Ctrl+Y undo and redo a value; the panel « Formulaire » follows the page and the
page follows the panel; with a tool of the bar on, the layer lets the clicks through.
"""

from __future__ import annotations

import base64

import pymupdf
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

FIELDS_JS = "async () => (await Editor.api('/api/overlay/fields')).fields"


def _open(page, ui, data, name="formulaire.pdf", pages=1):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 0")


def _layer(page):
    return page.locator("#form-layer")


def _wait_api(page, js_predicate):
    """Wait until the fields read by the API satisfy ``js_predicate`` (a JS function of the list)."""
    return f.wait_fields(page, js_predicate)


def _zoom_to(page, label):
    while page.locator("#zoom-factor").inner_text() != label:
        page.locator("#btn-zoom-in").click()
    page.wait_for_function("document.getElementById('page-image').complete")


def _check_rects(page, data, page_no):
    doc = pymupdf.open("pdf", data)
    pdf_page = doc[page_no]
    img = page.locator("#page-image").bounding_box()
    scale = img["width"] / pdf_page.rect.width
    errors = []
    for w in pdf_page.widgets():
        shown = pymupdf.Rect(w.rect) * pdf_page.rotation_matrix
        key = f"{page_no}:{w.xref}"
        el = page.locator(f'#form-layer [data-key="{key}"]')
        if w.field_type in (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON):
            el = el.locator("xpath=..")
        box = el.bounding_box()
        want = (img["x"] + shown.x0 * scale, img["y"] + shown.y0 * scale, shown.width * scale, shown.height * scale)
        got = (box["x"], box["y"], box["width"], box["height"])
        if any(abs(a - b) > 2 for a, b in zip(got, want)):
            errors.append((w.field_name, got, want))
    assert not errors, errors


def test_controls_lie_on_the_fields_at_100_and_200_percent_and_on_a_turned_page(page, ui):
    data = f.rotated_pdf()
    _open(page, ui, data, pages=2)
    # the fields of the first page (since the fix of 2026-11-29 the layer also carries those of the
    # other pages in sight, each on its own page)
    expect(_layer(page).locator('.e08f-field[data-key^="0:"]')).to_have_count(2)
    _check_rects(page, data, 0)
    _zoom_to(page, "200 %")
    _check_rects(page, data, 0)
    page.locator('.thumb[data-page="1"]').click()
    page.wait_for_function("document.querySelector('#form-layer [data-key^=\"1:\"]')")
    _check_rects(page, data, 1)
    page.locator("#btn-zoom-out").click()
    page.locator("#btn-zoom-out").click()
    page.locator("#btn-zoom-out").click()
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    _check_rects(page, data, 1)


def test_light_blue_fields_and_read_only_apart(page, ui):
    _open(page, ui, f.readonly_pdf())
    libre = _layer(page).get_by_label("libre")
    fixe = _layer(page).get_by_label("fixe", exact=True)
    expect(libre).to_be_editable()
    expect(fixe).to_be_disabled()
    expect(fixe).to_have_value("Valeur fixe")
    expect(_layer(page).get_by_label("case_fixe")).to_be_disabled()
    blue = libre.evaluate("e => getComputedStyle(e).backgroundColor")
    grey = fixe.evaluate("e => getComputedStyle(e).backgroundColor")
    assert blue == "rgb(220, 233, 252)" and grey != blue


def test_every_kind_typed_on_the_page_is_read_back_by_the_api(page, ui):
    _open(page, ui, f.kinds_pdf())
    layer = _layer(page)
    nom = layer.get_by_label("nom", exact=True)
    nom.click()
    expect(nom).to_be_focused()
    page.keyboard.type("Jeanne Martin")
    page.keyboard.press("Tab")
    remarque = layer.get_by_label("remarque")
    expect(remarque).to_be_focused()
    page.keyboard.type("Ligne une")
    page.keyboard.press("Enter")
    page.keyboard.type("x" * 60)  # beyond the MaxLen of 40: the field stops at 40
    expect(remarque).to_have_value(("Ligne une\n" + "x" * 60)[:40])
    layer.get_by_label("accord").click()
    layer.get_by_label("optin").click()
    layer.get_by_label("Nature : Résidence secondaire").click()
    layer.get_by_label("Nature : Parts de SCI").click()
    layer.get_by_label("ville", exact=True).select_option("Lyon")
    libre = layer.get_by_label("ville_libre")
    libre.fill("Nantes")
    libre.press("Enter")
    layer.get_by_label("couleurs").select_option(["Rouge", "Bleu"])
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'couleurs').values.join() === 'Rouge,Bleu'")
    fields = page.evaluate(FIELDS_JS)
    by = {x["name"] + ("/" + x["on_state"] if x["kind"] == "radio" else ""): x for x in fields}
    assert by["nom"]["value"] == "Jeanne Martin"
    assert by["remarque"]["value"] == ("Ligne une\n" + "x" * 60)[:40]
    assert by["accord"]["value"] is True and by["optin"]["value"] is True
    assert [n for n in f.NATURE if by["Nature/" + n]["value"]] == ["Parts de SCI"]
    assert by["ville"]["value"] == "Lyon" and by["ville_libre"]["value"] == "Nantes"
    assert by["couleurs"]["values"] == ["Rouge", "Bleu"]
    expect(layer.get_by_label("Nature : Résidence secondaire")).not_to_be_checked()
    assert page.evaluate("Editor.state.doc.undo_label") == "Remplissage d'un champ"


def test_tab_and_shift_tab_follow_the_order_of_tabulation(page, ui):
    _open(page, ui, f.table_pdf())
    layer = _layer(page)
    layer.get_by_label(f.TABLE_NAMES[0]).click()
    for name in f.TABLE_NAMES[1:]:
        page.keyboard.press("Tab")
        expect(layer.get_by_label(name)).to_be_focused()
    page.keyboard.press("Shift+Tab")
    expect(layer.get_by_label(f.TABLE_NAMES[2])).to_be_focused()


def test_typing_writes_once_on_leaving_then_ctrl_z_and_ctrl_y(page, ui):
    _open(page, ui, f.kinds_pdf())
    layer = _layer(page)
    nom = layer.get_by_label("nom", exact=True)
    nom.click()
    page.keyboard.type("Dupont")
    # nothing written while typing
    assert page.evaluate("Editor.state.doc.can_undo") is False
    page.keyboard.press("Tab")
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'nom').value === 'Dupont'")
    layer.get_by_label("accord").click()
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'accord').value === true")
    # Ctrl+Z on the page, out of a field: one step per value
    page.locator("#page-image").click(position={"x": 300, "y": 700})
    page.keyboard.press("Control+z")
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'accord').value === false")
    expect(layer.get_by_label("accord")).not_to_be_checked()
    expect(nom).to_have_value("Dupont")
    page.keyboard.press("Control+z")
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'nom').value === ''")
    expect(nom).to_have_value("")
    page.keyboard.press("Control+y")
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'nom').value === 'Dupont'")
    expect(nom).to_have_value("Dupont")
    # Ctrl+Z with the focus on a box undoes the document too
    layer.get_by_label("optin").click()
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'optin').value === true")
    page.keyboard.press("Control+z")
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'optin').value === false")


def test_the_panel_follows_the_page_and_the_page_follows_the_panel(page, ui):
    _open(page, ui, f.kinds_pdf())
    layer = _layer(page)
    ui.open_task(page, "Formulaire")
    panel = page.locator("#panel-form")
    layer.get_by_label("nom", exact=True).fill("Depuis la page")
    layer.get_by_label("nom", exact=True).press("Tab")
    expect(panel.get_by_label("nom", exact=True)).to_have_value("Depuis la page")
    layer.get_by_label("couleurs").select_option(["Vert", "Jaune"])
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'couleurs').values.join() === 'Vert,Jaune'")
    expect(panel.get_by_label("couleurs")).to_have_values(["Vert", "Jaune"])
    panel.get_by_label("accord").check()
    expect(layer.get_by_label("accord")).to_be_checked()
    ville = layer.get_by_label("ville", exact=True)
    # the label of the panel holds the option shown: the select is found by its key
    panel.locator(f'select[data-key="{ville.get_attribute("data-key")}"]').select_option("Marseille")
    expect(ville).to_have_value("Marseille")
    box = panel.get_by_label("remarque")
    box.fill("Depuis le panneau")
    box.press("Tab")
    expect(layer.get_by_label("remarque")).to_have_value("Depuis le panneau")


def test_a_tool_of_the_bar_on_lets_the_clicks_through_to_the_page(page, ui):
    _open(page, ui, f.kinds_pdf())
    layer = _layer(page)
    expect(layer).not_to_have_class("e08f-layer e08f-off")
    ui.command(page, "Cocher").click()
    expect(layer).to_have_class("e08f-layer e08f-off")
    box = layer.get_by_label("nom", exact=True).bounding_box()
    hit = page.evaluate("([x, y]) => document.elementFromPoint(x, y).id",
                        [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
    assert hit == "page-image"
    ui.command(page, "Cocher").click()
    expect(layer).to_have_class("e08f-layer")
    ui.command(page, "Texte").click()
    expect(layer).to_have_class("e08f-layer e08f-off")


# ---- point 23: save as, open again, values and appearances read back ---------------------

RENDER_JS = """async () => {
  const s = Editor.state;
  const url = document.getElementById('page-image').getAttribute('src');
  const bytes = new Uint8Array(await (await fetch(url)).arrayBuffer());
  let text = '';
  for (const b of bytes) text += String.fromCharCode(b);
  return {png: btoa(text), width: s.doc.pages[s.page].width};
}"""


def _dark_inside(page, rect):
    """Dark pixels of the page image shown by the editor, inside ``rect`` shrunk by 3 points (no border)."""
    got = page.evaluate(RENDER_JS)
    pix = pymupdf.Pixmap(base64.b64decode(got["png"]))
    s = pix.width / got["width"]
    x0, y0, x1, y1 = (int((v + d) * s) for v, d in zip(rect, (3, 3, -3, -3)))
    dark = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            r, g, b = pix.pixel(x, y)[:3]
            if r < 128 and g < 128 and b < 128:
                dark += 1
    return dark


def test_every_kind_saved_then_opened_again_reads_back_values_and_appearances(page, ui, tmp_path):
    _open(page, ui, f.kinds_pdf())
    layer = _layer(page)
    layer.get_by_label("nom", exact=True).fill("Jeanne Martin")
    layer.get_by_label("nom", exact=True).press("Tab")
    remarque = layer.get_by_label("remarque")
    remarque.fill("Ligne une\nLigne deux")
    remarque.press("Tab")
    layer.get_by_label("accord").click()
    optin = layer.get_by_label("optin")
    optin.click()
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'optin').value === true")
    optin.click()  # checked then unchecked: written Off
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'optin').value === false")
    layer.get_by_label("Nature : Résidence principale").click()
    layer.get_by_label("Nature : Parts de SCI").click()
    layer.get_by_label("ville", exact=True).select_option("Marseille")
    libre = layer.get_by_label("ville_libre")
    libre.fill("Nantes")
    libre.press("Enter")
    layer.get_by_label("couleurs").select_option(["Vert", "Jaune"])
    _wait_api(page, "(fs) => fs.find((x) => x.name === 'couleurs').values.join() === 'Vert,Jaune'")
    target = tmp_path / "rempli.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    # opened again from the file written, through « Ouvrir »
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(str(target))
    page.wait_for_function("Editor.state.doc && !Editor.state.doc.can_undo && !Editor.state.doc.modified")
    ui.wait_open(page, "rempli.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    fields = page.evaluate(FIELDS_JS)
    by = {x["name"] + ("/" + x["on_state"] if x["kind"] == "radio" else ""): x for x in fields}
    assert by["nom"]["value"] == "Jeanne Martin"
    assert by["remarque"]["value"] == "Ligne une\nLigne deux"
    assert by["accord"]["value"] is True and by["optin"]["value"] is False
    assert [n for n in f.NATURE if by["Nature/" + n]["value"]] == ["Parts de SCI"]
    assert by["ville"]["value"] == "Marseille" and by["ville_libre"]["value"] == "Nantes"
    assert by["couleurs"]["values"] == ["Vert", "Jaune"]
    # the controls of the page show the values read again
    expect(layer.get_by_label("nom", exact=True)).to_have_value("Jeanne Martin")
    expect(layer.get_by_label("accord")).to_be_checked()
    expect(layer.get_by_label("optin")).not_to_be_checked()
    expect(layer.get_by_label("Nature : Parts de SCI")).to_be_checked()
    # appearances, in the rendering of the page the editor shows
    assert _dark_inside(page, by["accord"]["rect"]) > 10
    assert _dark_inside(page, by["optin"]["rect"]) == 0
    assert _dark_inside(page, by["Nature/Parts de SCI"]["rect"]) > 10
    assert _dark_inside(page, by["Nature/Résidence principale"]["rect"]) == 0
    assert _dark_inside(page, by["Nature/Résidence secondaire"]["rect"]) == 0
    # the text values are drawn too (appearance streams written in the file)
    doc = pymupdf.open(target)
    text = doc[0].get_text("text", clip=pymupdf.Rect(by["nom"]["rect"]))
    assert "Jeanne Martin" in text
    assert "Marseille" in doc[0].get_text("text", clip=pymupdf.Rect(by["ville"]["rect"]))
