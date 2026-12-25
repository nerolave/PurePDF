"""Step 11, recipe points 8 to 11 in Chromium: Ctrl+click unticks a box or unchooses a radio group.

Gestures of a user: the mouse of Playwright with the key Control held (page.keyboard),
on the controls of the form drawn on the page (formulaire.js). Point 8: Ctrl+click on a
ticked box unticks it, on a chosen radio unchooses its whole group; on a box not ticked
or a radio not chosen it does what a plain click does; a plain click keeps its effect;
with a tool of the bar armed, the Ctrl+click goes to the page. Point 9: one step of the
history (Annuler and Ctrl+Z give it back, Rétablir and Ctrl+Y undo it again), a read only
field does not change. Point 10: saved then reopened, the fields read Off (/V and /AS), the
others unchanged. Point 11: the gesture is told by the tooltip of the boxes and radios,
the help of the panel Formulaire and docs/guide.md.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

GUIDE = Path(__file__).resolve().parents[2] / "docs" / "guide.md"
SCI = "Nature : Parts de SCI"
PRINCIPALE = "Nature : Résidence principale"


def _open(page, ui, data, name="formulaire.pdf"):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 0")


def _layer(page):
    return page.locator("#form-layer")


def _center(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def _ctrl_click(page, locator):
    x, y = _center(locator)
    page.keyboard.down("Control")
    try:
        page.mouse.click(x, y)
    finally:
        page.keyboard.up("Control")


def _click(page, locator):
    page.mouse.click(*_center(locator))


def _nature(page):
    """The values of the three radio buttons of « Nature » read by the API."""
    fields = page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")
    return [x["value"] for x in fields if x["name"] == "Nature"]


def _wait(page, predicate):
    return f.wait_fields(page, predicate)


NATURE_OFF = "(fs) => fs.filter((x) => x.name === 'Nature').every((x) => !x.value)"
SCI_ON = "(fs) => fs.find((x) => x.name === 'Nature' && x.on_state.includes('SCI')).value === true"


def _radios_shown_unchecked(page):
    for label in (PRINCIPALE, "Nature : Résidence secondaire", SCI):
        expect(_layer(page).get_by_label(label)).not_to_be_checked()


def test_ctrl_click_unticks_a_box_and_unchooses_a_radio_group(page, ui):
    _open(page, ui, f.kinds_pdf())
    layer = _layer(page)
    accord, sci = layer.get_by_label("accord"), layer.get_by_label(SCI)
    _click(page, accord)
    _wait(page, "(fs) => fs.find((x) => x.name === 'accord').value === true")
    _click(page, sci)
    _wait(page, SCI_ON)
    expect(sci).to_be_checked()
    _ctrl_click(page, accord)
    _wait(page, "(fs) => fs.find((x) => x.name === 'accord').value === false")
    expect(accord).not_to_be_checked()
    _ctrl_click(page, sci)
    _wait(page, NATURE_OFF)
    _radios_shown_unchecked(page)
    page.wait_for_timeout(300)
    _radios_shown_unchecked(page)  # the refresh after the write keeps them unchosen
    assert _nature(page) == [False, False, False]


def test_ctrl_click_on_a_box_not_ticked_or_a_radio_not_chosen_does_what_a_click_does(page, ui):
    _open(page, ui, f.kinds_pdf())
    layer = _layer(page)
    _ctrl_click(page, layer.get_by_label("optin"))
    _wait(page, "(fs) => fs.find((x) => x.name === 'optin').value === true")
    expect(layer.get_by_label("optin")).to_be_checked()
    _ctrl_click(page, layer.get_by_label(SCI))
    _wait(page, SCI_ON)
    expect(layer.get_by_label(SCI)).to_be_checked()
    # Ctrl+click on another button of the group, not chosen: it is chosen, the former one leaves
    _ctrl_click(page, layer.get_by_label(PRINCIPALE))
    _wait(page, "(fs) => fs.filter((x) => x.name === 'Nature').map((x) => x.value).join() === 'true,false,false'")


def test_a_plain_click_on_a_chosen_radio_keeps_it_chosen(page, ui):
    _open(page, ui, f.kinds_pdf())
    sci = _layer(page).get_by_label(SCI)
    before = page.evaluate("Editor.state.doc.revision")
    _click(page, sci)
    _wait(page, SCI_ON)
    # the engine has the value before the page has its revision
    page.wait_for_function("(r) => Editor.state.doc.revision > r", arg=before)
    revision = page.evaluate("Editor.state.doc.revision")
    _click(page, sci)
    page.wait_for_timeout(600)
    expect(sci).to_be_checked()
    assert _nature(page) == [False, False, True]
    assert page.evaluate("Editor.state.doc.revision") == revision  # nothing written


def test_one_step_of_history_undone_and_redone_by_keys_and_buttons(page, ui):
    _open(page, ui, f.kinds_pdf())
    sci = _layer(page).get_by_label(SCI)
    _click(page, sci)
    _wait(page, SCI_ON)
    _ctrl_click(page, sci)
    _wait(page, NATURE_OFF)
    # Ctrl+Z with the focus on the radio: one undo gives the choice back (one step)
    page.keyboard.press("Control+z")
    _wait(page, SCI_ON)
    expect(sci).to_be_checked()
    page.keyboard.press("Control+y")
    _wait(page, NATURE_OFF)
    expect(sci).not_to_be_checked()
    page.get_by_role("button", name="Annuler", exact=True).click()
    _wait(page, SCI_ON)
    expect(sci).to_be_checked()
    page.get_by_role("button", name="Rétablir", exact=True).click()
    _wait(page, NATURE_OFF)
    expect(sci).not_to_be_checked()


def _readonly_chosen_pdf() -> bytes:
    """kinds_pdf with « Nature » read only, its first button chosen, and « accord » read only, ticked."""
    doc = pymupdf.open("pdf", f.kinds_pdf())
    for w in doc[0].widgets():
        if w.field_name == "Nature" and doc.xref_get_key(w.xref, "Parent")[0] == "xref":
            parent = int(doc.xref_get_key(w.xref, "Parent")[1].split()[0])
            state = [k for k in doc.xref_get_key(w.xref, "AP/N")[1].strip("<>").split("/")
                     if k and k.split()[0] != "Off"][0].split()[0]
            doc.xref_set_key(parent, "Ff", str(int(doc.xref_get_key(parent, "Ff")[1]) | 1))
            doc.xref_set_key(parent, "V", "/" + state)
            doc.xref_set_key(w.xref, "AS", "/" + state)
            break
    for w in doc[0].widgets():
        if w.field_name == "accord":
            doc.xref_set_key(w.xref, "Ff", "1")
            doc.xref_set_key(w.xref, "V", "/Oui")
            doc.xref_set_key(w.xref, "AS", "/Oui")
    data = doc.tobytes()
    doc.close()
    return data


def test_a_read_only_field_does_not_change(page, ui):
    _open(page, ui, _readonly_chosen_pdf())
    layer = _layer(page)
    principale, accord = layer.get_by_label(PRINCIPALE), layer.get_by_label("accord")
    expect(principale).to_be_checked()  # preconditions: chosen, ticked, read only
    expect(accord).to_be_checked()
    expect(principale).to_be_disabled()
    _ctrl_click(page, principale)
    _ctrl_click(page, accord)
    page.wait_for_timeout(600)
    expect(principale).to_be_checked()
    expect(accord).to_be_checked()
    assert _nature(page)[0] is True
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_with_a_tool_armed_the_ctrl_click_goes_to_the_page(page, ui):
    _open(page, ui, f.kinds_pdf())
    sci = _layer(page).get_by_label(SCI)
    _click(page, sci)
    _wait(page, SCI_ON)
    ui.command(page, "Texte").click()
    expect(_layer(page)).to_have_class("e08f-layer e08f-off")
    x, y = _center(sci)
    assert page.evaluate("([x, y]) => document.elementFromPoint(x, y).id", [x, y]) == "page-image"
    _ctrl_click(page, sci)
    page.wait_for_timeout(600)
    assert _nature(page) == [False, False, True]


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


def test_saved_then_reopened_the_fields_read_off(page, ui, tmp_path):
    _open(page, ui, f.kinds_pdf())
    layer = _layer(page)
    layer.get_by_label("nom", exact=True).fill("Jeanne Martin")
    layer.get_by_label("nom", exact=True).press("Tab")
    _wait(page, "(fs) => fs.find((x) => x.name === 'nom').value === 'Jeanne Martin'")
    _click(page, layer.get_by_label("optin"))
    _wait(page, "(fs) => fs.find((x) => x.name === 'optin').value === true")
    _click(page, layer.get_by_label("accord"))
    _click(page, layer.get_by_label(SCI))
    _wait(page, SCI_ON)
    _ctrl_click(page, layer.get_by_label("accord"))
    _wait(page, "(fs) => fs.find((x) => x.name === 'accord').value === false")
    _ctrl_click(page, layer.get_by_label(SCI))
    _wait(page, NATURE_OFF)
    target = tmp_path / "decoche.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert _states(target, "Nature") == [("/Off", "/Off")] * 3
    assert _states(target, "accord") == [("/Off", "/Off")]
    assert _states(target, "optin") == [("/On", "/On")]  # the other fields unchanged
    doc = pymupdf.open(target)
    try:
        values = {w.field_name: w.field_value for w in doc[0].widgets()}
    finally:
        doc.close()
    assert values["nom"] == "Jeanne Martin" and values["ville"] == "Paris"


def test_the_gesture_is_told_by_tooltips_the_panel_and_the_guide(page, ui):
    _open(page, ui, f.kinds_pdf())
    boxes = _layer(page).locator('input[type="checkbox"], input[type="radio"]')
    expect(boxes).to_have_count(5)
    for title in boxes.evaluate_all("els => els.map((e) => e.title)"):
        assert "Ctrl+clic pour décocher" in title, title
    # the help of the panel Formulaire, shown in it
    ui.open_task(page, "Formulaire")
    help_card = page.locator("#side .tip", has_text="Ctrl+clic")
    expect(help_card).to_be_visible()
    expect(help_card).to_contain_text("décoche")
    guide = " ".join(GUIDE.read_text(encoding="utf-8").split())
    assert "Ctrl+clic sur une case cochée ou sur un bouton radio choisi le décoche" in guide
