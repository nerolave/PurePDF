"""Step 63, points 1 to 3, 6, 7, 10 and 11 of the recipe, by the page: the button « Données du
formulaire » after « Exporter » in « Convertir », inactive without document, its window of two
choices, Échap, the name proposed <name>_donnees.json, the message of the import that counts and
names the fields skipped, Ctrl+Z that undoes the whole import, and a PDF without form.
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e63_pdfs as g
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

BUTTON = "Données du formulaire"


def _choose(page, ui, choice):
    ui.command(page, BUTTON).click()
    dialog = page.get_by_role("dialog", name=BUTTON, exact=True)
    expect(dialog).to_be_visible()
    if choice is None:
        return dialog
    dialog.get_by_role("button", name=choice, exact=True).click()
    expect(dialog).to_be_hidden()
    return dialog


def _fields(page) -> dict:
    reply = page.evaluate("Editor.api('/api/overlay/fields')")
    return {w["name"]: w for w in reply["fields"]}


def _import(page, ui, data: bytes):
    with page.expect_file_chooser() as chooser:
        _choose(page, ui, "Importer un JSON")
    chooser.value.set_files(files=[{"name": "donnees.json", "mimeType": "application/json", "buffer": data}])


def test_the_button_follows_exporter_inactive_without_document(page, ui):
    labels = page.evaluate("""() => Array.from(document.querySelectorAll(
        '#extra-tools .task-cmds[data-task="convertir"] .cmd')).map(b => b.getAttribute('aria-label'))""")
    assert labels[-2:] == ["Exporter", BUTTON]
    expect(ui.command(page, BUTTON)).to_be_disabled()
    f.open_doc(page, g.form_pdf(), name="fiche.pdf")
    expect(ui.command(page, BUTTON)).to_be_enabled()


def test_the_window_has_two_choices_and_escape_closes_it(page, ui):
    f.open_doc(page, g.form_pdf(), name="fiche.pdf")
    dialog = _choose(page, ui, None)
    for name in ("Exporter en JSON", "Importer un JSON", "Annuler"):
        expect(dialog.get_by_role("button", name=name, exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(page.get_by_label("Chemin du fichier")).to_be_hidden()
    _choose(page, ui, "Annuler")
    expect(page.get_by_label("Chemin du fichier")).to_be_hidden()


def test_export_proposes_the_name_and_writes_the_json(page, ui, tmp_path):
    f.open_doc(page, g.form_pdf(), name="fiche.pdf")
    _choose(page, ui, "Exporter en JSON")
    field = page.get_by_label("Chemin du fichier")
    expect(field).to_have_value("fiche_donnees.json")
    out = tmp_path / "fiche_donnees.json"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Données du formulaire exportées\u00a0: 9 champs dans " + str(out) + ".")
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["pdf"] == "fiche.pdf" and len(data["champs"]) == 9


def test_import_counts_names_the_skips_and_ctrl_z_undoes_it_at_once(page, ui):
    f.open_doc(page, g.form_pdf(), name="fiche.pdf")
    payload = {"champs": [
        {"nom": "nom", "valeur": "Hélène"},
        {"nom": "accord", "valeur": True},
        {"nom": "reponse", "valeur": "Oui"},
        {"nom": "fixe", "valeur": "autre"},
        {"nom": "inconnu", "valeur": "x"},
    ]}
    _import(page, ui, json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    f.wait_message(page, "warning", "Formulaire rempli depuis le fichier\u00a0: 3 champs remplis. 2 champs sautés\u00a0: "
                   "« fixe » (en lecture seule) ; « inconnu » (absent du document).")
    page.wait_for_function("Editor.state.doc.undo_label === 'Import des données du formulaire'")
    fields = _fields(page)
    assert fields["nom"]["value"] == "Hélène" and fields["accord"]["value"] is True
    expect(page.locator("#btn-save-menu")).to_be_visible()  # the bar since 2026-12-10: one menu
    assert f.doc_state(page)["modified"] is True
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")
    fields = _fields(page)
    assert fields["nom"]["value"] == "" and fields["accord"]["value"] is False
    assert not any(w["value"] for w in fields.values() if w["kind"] == "radio")


def test_a_bad_file_is_refused_clearly(page, ui):
    f.open_doc(page, g.form_pdf(), name="fiche.pdf")
    _import(page, ui, b"ceci n'est pas du json")
    f.wait_message(page, "error", "Ce fichier n'est pas un fichier JSON lisible. Le formulaire n'a pas changé.")
    assert f.doc_state(page)["can_undo"] is False


def test_a_pdf_without_form_says_so_without_any_file_dialog(page, ui):
    f.open_doc(page, g.plain_pdf(), name="texte.pdf")
    for choice in ("Exporter en JSON", "Importer un JSON"):
        _choose(page, ui, choice)
        f.wait_message(page, "info", "Ce PDF ne contient aucun champ de formulaire")
        expect(page.get_by_label("Chemin du fichier")).to_be_hidden()
    assert page.locator(".message.info").filter(has_text="aucun champ de formulaire").count() == 1
