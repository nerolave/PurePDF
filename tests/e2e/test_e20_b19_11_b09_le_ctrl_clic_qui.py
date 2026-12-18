"""Step 20, B19 (B09 of step 11): Ctrl+click unchooses a radio group in the list of the panel too.

Defect: the Ctrl+click that unchooses a chosen radio button (step 11) is caught only by the
form drawn on the page (formulaire.js). In the list of the panel « Formulaire » (overlay.js,
radioGroup), a Ctrl+click on the chosen radio does what a plain click does: it stays chosen,
and the help of the panel says the gesture works « Sur la page » only.

Expected (recette 20, point 19): in the list of the panel, Ctrl+click on a chosen radio
unchooses its whole group as on the page, and the document saved then reopened by PyMuPDF
reads « aucun choix » (/V and /AS Off on every button of the group), the other fields kept.
A plain click on the chosen radio keeps it chosen, as on the page.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

NATURE_OFF = "(fs) => fs.filter((x) => x.name === 'Nature').every((x) => !x.value)"
SCI_ON = "(fs) => fs.find((x) => x.name === 'Nature' && x.on_state.includes('SCI')).value === true"


def _panel_radio(page, part):
    return page.locator("#panel-form fieldset", has_text="Nature").get_by_label(part)


def _states(path, name):
    doc = pymupdf.open(path)
    try:
        out = []
        for w in doc[0].widgets():
            if w.field_name != name:
                continue
            kind, parent = doc.xref_get_key(w.xref, "Parent")
            holder = int(parent.split()[0]) if kind == "xref" else w.xref
            out.append((doc.xref_get_key(holder, "V")[1], doc.xref_get_key(w.xref, "AS")[1]))
        return out
    finally:
        doc.close()


def _open(page, ui):
    ui.open_bytes(page, "formulaire.pdf", f.kinds_pdf())
    ui.wait_open(page, "formulaire.pdf", 1)
    ui.open_task(page, "Formulaire")
    expect(_panel_radio(page, "SCI")).to_be_visible()


def test_ctrl_click_in_the_list_of_the_panel_unchooses_the_group_and_saves_no_choice(page, ui, tmp_path):
    _open(page, ui)
    sci = _panel_radio(page, "SCI")
    sci.click()
    f.wait_fields(page, SCI_ON)
    expect(_panel_radio(page, "SCI")).to_be_checked()  # the decor: chosen from the list

    page.keyboard.down("Control")
    try:
        _panel_radio(page, "SCI").click()
    finally:
        page.keyboard.up("Control")
    fields = f.wait_fields(page, NATURE_OFF)

    assert all(not x["value"] for x in fields if x["name"] == "Nature")
    radios = page.locator("#panel-form fieldset", has_text="Nature").locator("input[type=radio]")
    expect(radios).to_have_count(3)
    for i in range(3):
        expect(radios.nth(i)).not_to_be_checked()
    for label in ("Nature : Résidence principale", "Nature : Résidence secondaire", "Nature : Parts de SCI"):
        expect(page.locator("#form-layer").get_by_label(label)).not_to_be_checked()  # the page follows

    target = tmp_path / "aucun-choix.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert _states(target, "Nature") == [("/Off", "/Off")] * 3, _states(target, "Nature")


def test_a_plain_click_on_the_chosen_radio_of_the_list_keeps_it_chosen(page, ui):
    _open(page, ui)
    _panel_radio(page, "SCI").click()
    f.wait_fields(page, SCI_ON)
    _panel_radio(page, "SCI").click()
    page.wait_for_timeout(500)
    expect(_panel_radio(page, "SCI")).to_be_checked()
    f.wait_fields(page, SCI_ON)


def test_the_help_of_the_panel_says_the_gesture_holds_in_the_list(page, ui):
    _open(page, ui)
    tip = page.locator("#side .tip", has_text="Ctrl+clic")
    expect(tip).to_be_visible()
    expect(tip).to_contain_text("dans cette liste")
