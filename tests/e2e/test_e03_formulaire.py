"""Step 03 from the page: the Formulaire panel (recette 03, points 12, 14, 15 and 16)."""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e01_pdfs, e03_pdfs


def _panel(page):
    return page.locator("#panel-form")


def _open(page, ui, data, name="formulaire.pdf", pages=2):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    ui.open_task(page, "Formulaire")


def _changed(page, count):
    expect(page.locator("#doc-modified")).to_be_visible()
    page.wait_for_function(f"Editor.state.doc && Editor.state.doc.undo_label === 'Remplissage d\\'un champ'")


def test_fields_listed_by_page_with_a_control_per_kind(page, ui):
    _open(page, ui, e03_pdfs.form_pdf())
    panel = _panel(page)
    expect(panel.get_by_role("heading", name="Formulaire")).to_be_visible()
    expect(panel.locator("h3")).to_have_text(["Page 1", "Page 2"])
    expect(panel.get_by_label("nom")).to_have_attribute("type", "text")
    expect(panel.get_by_label("accord")).to_have_attribute("type", "checkbox")
    expect(panel.get_by_role("radio")).to_have_count(2)
    expect(panel.get_by_role("group", name="reponse")).to_be_visible()
    expect(panel.get_by_label("ville")).to_have_value("Paris")
    expect(panel.get_by_role("combobox", name="ville")).to_be_visible()
    expect(panel.get_by_role("listbox", name="couleur")).to_be_visible()
    expect(panel.get_by_label("fixe")).to_be_disabled()
    expect(panel.get_by_label("fixe")).to_have_value("Valeur fixe")


def test_fill_every_kind_undo_redo_and_read_back(page, ui, tmp_path):
    _open(page, ui, e03_pdfs.form_pdf())
    panel = _panel(page)
    panel.get_by_label("nom").fill("Jeanne Martin")
    panel.get_by_label("nom").press("Tab")
    _changed(page, 1)
    panel.get_by_label("accord").check()
    expect(page.locator("#btn-undo")).to_be_enabled()
    panel.get_by_role("radio", name="Oui").check()
    page.wait_for_function("document.querySelector('#panel-form input[type=radio]').checked")
    panel.get_by_role("radio", name="Non").check()
    expect(panel.get_by_role("radio", name="Oui")).not_to_be_checked()
    panel.get_by_label("ville").select_option("Lyon")
    expect(panel.get_by_label("ville")).to_have_value("Lyon")
    panel.get_by_label("couleur").select_option("Vert")
    expect(panel.get_by_label("couleur")).to_have_value("Vert")
    # Ctrl+Z on the page (not in a field) undoes the last change, the panel follows.
    page.locator("#page-image").click()
    page.keyboard.press("Control+z")
    expect(panel.get_by_label("couleur")).not_to_have_value("Vert")
    page.keyboard.press("Control+y")
    expect(panel.get_by_label("couleur")).to_have_value("Vert")
    target = tmp_path / "rempli.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    doc = pymupdf.open(target)
    pages = [doc[0], doc[1]]
    values = {}
    for p in pages:
        for w in p.widgets():
            values.setdefault(w.field_name, []).append((w.field_value, w.on_state()))
    assert values["nom"][0][0] == "Jeanne Martin"
    assert values["accord"][0][0] == values["accord"][0][1] != "Off"
    assert [on for value, on in values["reponse"] if value == on] == ["Non"]
    assert values["ville"][0][0] == "Lyon"
    assert values["couleur"][0][0] in ("Vert", ["Vert"])
    assert values["fixe"][0][0] == "Valeur fixe"


def test_read_only_refused_by_the_api_in_french(page, ui):
    _open(page, ui, e03_pdfs.form_pdf())
    xref = page.evaluate("""async () => (await Editor.api('/api/overlay/fields')).fields
        .find(f => f.name === 'fixe').xref""")
    status = page.evaluate(f"""async () => {{
        try {{ await Editor.api('/api/overlay/field', {{json: {{page: 0, xref: {xref}, value: 'x'}}, quiet: true}}); }}
        catch (e) {{ return [e.status, e.code]; }} }}""")
    assert status == [409, "field_readonly"]
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_document_without_field_says_so(page, ui):
    _open(page, ui, e01_pdfs.simple_pdf(), name="simple.pdf", pages=1)
    expect(_panel(page)).to_contain_text("Ce document n'a aucun champ de formulaire.")


def test_xfa_only_and_hybrid_warnings(page, ui):
    _open(page, ui, e03_pdfs.xfa_only_pdf(), name="xfa.pdf", pages=1)
    expect(_panel(page).locator(".e03-warning")).to_have_text("Ce type de formulaire (XFA) n'est pas pris en charge.")
    _open(page, ui, e03_pdfs.hybrid_pdf(), name="hybride.pdf", pages=2)
    warning = _panel(page).locator(".e03-warning")
    expect(warning).to_contain_text("type non pris en charge (XFA)")
    expect(warning).to_contain_text("seuls les champs listés ci-dessous peuvent être remplis")
    _panel(page).get_by_label("nom").fill("Hybride")
    _panel(page).get_by_label("nom").press("Tab")
    expect(page.locator("#doc-modified")).to_be_visible()
