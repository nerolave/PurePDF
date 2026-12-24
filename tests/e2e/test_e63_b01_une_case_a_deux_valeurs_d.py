"""Defect (step 63, points 3 and 9 of the recipe): a check box field whose two boxes carry two
export values (« Homme », « Femme », one field « sexe » with two kids, as many official forms
make a choice of one) loses the box ticked on the round trip.

The export writes only ``"valeur": true`` for the field, without saying which box is ticked nor
listing its ``choix``; the import of that file then ticks the first box. Ticked « Femme »,
exported then imported into the same PDF emptied, the form shows « Homme » ticked and « Femme »
not, under the message « 1 champ rempli », without any skipped field.
Expected: the import gives back the box ticked at the export (« Femme »), as point 9 requires.
"""

from __future__ import annotations

import json

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

BUTTON = "Données du formulaire"


def _kids_pdf() -> bytes:
    """One check box field « sexe », a parent with two kids of export values Homme and Femme."""
    doc = pymupdf.open()
    page = doc.new_page()
    for x in (50, 120):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
        w.field_name = "sexe"
        w.rect = pymupdf.Rect(x, 60, x + 16, 76)
        page.add_widget(w)
    widgets = list(page.widgets())
    parent = doc.get_new_xref()
    doc.update_object(parent, "<</FT/Btn/T(sexe)/V/Off/Kids[%d 0 R %d 0 R]>>"
                      % (widgets[0].xref, widgets[1].xref))
    for w, state in zip(widgets, ("Homme", "Femme")):
        for key in ("AP/N", "AP/D"):
            kind, value = doc.xref_get_key(w.xref, key)
            if kind == "dict":
                doc.xref_set_key(w.xref, key, value.replace("/Yes", "/" + state))
        for key in ("T", "FT", "V"):
            doc.xref_set_key(w.xref, key, "null")
        doc.xref_set_key(w.xref, "Parent", "%d 0 R" % parent)
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", "[%d 0 R]" % parent)
    data = doc.tobytes()
    doc.close()
    return data


def _boxes(page) -> dict:
    reply = page.evaluate("Editor.api('/api/overlay/fields')")
    return {w["on_state"]: w["value"] for w in reply["fields"] if w["name"] == "sexe"}


def _choose(page, ui, choice):
    ui.command(page, BUTTON).click()
    dialog = page.get_by_role("dialog", name=BUTTON, exact=True)
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name=choice, exact=True).click()
    expect(dialog).to_be_hidden()


def test_the_box_ticked_comes_back_after_export_then_import(page, ui, tmp_path):
    page.on("dialog", lambda d: d.accept())  # « abandonner les modifications ? » at the reopening
    data = _kids_pdf()
    f.open_doc(page, data, name="sexe.pdf")
    assert _boxes(page) == {"Homme": False, "Femme": False}
    reply = page.evaluate("Editor.api('/api/overlay/fields')")
    femme = next(w for w in reply["fields"] if w.get("on_state") == "Femme")
    page.evaluate("([p, x, t]) => Editor.api('/api/overlay/field', "
                  "{json: {page: p, xref: x, value: true, doc_token: t}})",
                  [femme["page"], femme["xref"], reply["doc_token"]])
    page.evaluate("Editor.refresh()")
    assert _boxes(page) == {"Homme": False, "Femme": True}  # precondition: « Femme » ticked

    out = tmp_path / "sexe_donnees.json"
    _choose(page, ui, "Exporter en JSON")
    f.answer_path(page, out)
    f.wait_message(page, "success", "Données du formulaire exportées")
    exported = out.read_bytes()
    assert json.loads(exported)["champs"][0]["nom"] == "sexe"

    f.open_doc(page, data, name="sexe_vide.pdf")
    assert _boxes(page) == {"Homme": False, "Femme": False}
    with page.expect_file_chooser() as chooser:
        _choose(page, ui, "Importer un JSON")
    chooser.value.set_files(files=[{"name": "sexe_donnees.json", "mimeType": "application/json",
                                    "buffer": exported}])
    expect(page.locator("#messages .message").filter(has_text="Formulaire rempli").last).to_be_visible()
    assert _boxes(page) == {"Homme": False, "Femme": True}
