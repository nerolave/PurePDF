"""Step 06, the panel "Structure" in the page: points 2, 3, 6, 7 and 8 of the recipe.

Helpers of the other test_e06 files of the page live here (conftest is the base's).
"""

from __future__ import annotations

import re

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e06_pdfs

SECTIONS = ["Métadonnées", "Protection", "Caviardages en attente", "Signets", "Polices", "Objets"]
LABELS = ["Titre", "Auteur", "Sujet", "Mots-clés", "Application", "Producteur"]
FIELDS = ["title", "author", "subject", "keywords", "creator", "producer"]


def panel(page):
    return page.locator("#panel-structure")


def open_case(page, ui, name: str) -> None:
    data = e06_pdfs.CASES[name]()
    ui.open_bytes(page, f"{name}.pdf", data)
    ui.wait_open(page, f"{name}.pdf", pymupdf.open("pdf", data).page_count)
    wait_loaded(page, ui=ui)


def open_path(page, path, password: str | None = None, *, ui) -> None:
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    if password is not None:
        page.locator("#password-input").fill(password)
        page.get_by_role("button", name="Ouvrir le document").click()
    page.wait_for_function("window.__opened && Editor.state.doc && Editor.state.doc.path")
    wait_loaded(page, ui=ui)


def wait_loaded(page, *, ui) -> None:
    ui.open_task(page, "Structure")
    expect(panel(page).get_by_role("heading", name="Objets")).to_be_visible()


def undo_key(page, key: str) -> None:
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press(key)


class Dialogs(list):
    """Messages of the dialogs seen; ``accept`` says the answer to the next ones."""
    accept = False


def answer_dialogs(page, accept: bool) -> Dialogs:
    """Accept (or dismiss) every window.confirm; returns the list of their messages."""
    seen = Dialogs()
    seen.accept = accept

    def handle(dialog):
        seen.append(dialog.message)
        dialog.accept() if seen.accept else dialog.dismiss()

    page.on("dialog", handle)
    return seen


def test_without_document_the_panel_says_so(page, ui):
    ui.open_task(page, "Structure")
    expect(panel(page).get_by_role("heading", name="Structure")).to_be_visible()
    expect(panel(page)).to_contain_text("Aucun document ouvert.")


def test_sections_in_order_and_values(page, ui):
    open_case(page, ui, "full")
    heads = panel(page).locator("h3").all_inner_texts()
    assert heads == SECTIONS
    for label, key in zip(LABELS, FIELDS):
        expect(panel(page).get_by_label(label, exact=True)).to_have_value(e06_pdfs.METADATA[key])
    expect(panel(page)).to_contain_text("Création\u00a0: 14 mars 2025 à 09:30")
    expect(panel(page)).to_contain_text("Modification\u00a0: 2 avril 2025 à 18:15")


def test_bookmarks_fonts_objects(page, ui):
    open_case(page, ui, "full")
    ui.open_section(page, "Signets")
    marks = panel(page).locator("section", has=page.get_by_role("heading", name="Signets")).locator("li")
    assert marks.all_inner_texts() == ["Introduction, page 1", "Contexte, page 2",
                                       "Détail du contexte, page 3",
                                       "Site de l'éditeur, adresse web : https://example.com/rapport"]
    assert [marks.nth(i).get_attribute("data-level") for i in range(4)] == ["1", "2", "3", "1"]
    pads = [marks.nth(i).evaluate("e => parseFloat(getComputedStyle(e).paddingLeft)") for i in range(3)]
    assert pads[0] < pads[1] < pads[2]
    assert panel(page).locator("section a").count() == 0  # no clickable link
    ui.open_section(page, "Polices")
    panel(page).get_by_text("3 polices").click()
    fonts = panel(page).locator("section", has=page.get_by_role("heading", name="Polices")).locator("li")
    assert sorted(fonts.all_inner_texts()) == sorted([
        "Arial Regular (TrueType), partielle, page 1",
        "Helvetica (Type1), non embarquée, pages 2, 3",
        "Georgia Regular (Type0), partielle, page 3",
    ])
    ui.open_section(page, "Objets")
    panel(page).get_by_text("Détail du fichier").click()
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    objects = panel(page).locator("dl").inner_text()
    for expected in (f"Version du PDF\n{doc.metadata['format'][4:]}",
                     f"Nombre d'objets\n{doc.xref_length() - 1}", "Nombre de pages\n3",
                     "Nombre d'images\n2", "Annotations\nRectangle : 1, Note : 2",
                     "Champs de formulaire\n1", "Pièces jointes\nannexe.txt",
                     "Chiffrement\naucun", "Signature numérique\nnon"):
        assert expected in objects, (expected, objects)


def test_bare_document(page, ui):
    open_case(page, ui, "bare")
    ui.open_section(page, "Signets")
    expect(panel(page)).to_contain_text("Aucun signet.")
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    for label in LABELS:
        expect(panel(page).get_by_label(label, exact=True)).to_have_value("")


def test_apply_metadata_undo_redo(page, ui):
    open_case(page, ui, "full")
    panel(page).get_by_label("Titre", exact=True).fill("Titre changé")
    panel(page).get_by_label("Auteur", exact=True).fill("")
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message.success").last).to_have_text("Métadonnées appliquées.")
    expect(page.locator("#doc-modified")).to_be_visible()
    with document.locked() as doc:
        assert doc.metadata["title"] == "Titre changé" and doc.metadata["author"] == ""
    undo_key(page, "Control+z")
    expect(panel(page).get_by_label("Titre", exact=True)).to_have_value("Rapport annuel")
    expect(panel(page).get_by_label("Auteur", exact=True)).to_have_value("Claire Martin")
    undo_key(page, "Control+y")
    expect(panel(page).get_by_label("Titre", exact=True)).to_have_value("Titre changé")
    with document.locked() as doc:
        assert doc.metadata["title"] == "Titre changé"


def test_bad_field_refused_by_a_french_message(page, ui):
    open_case(page, ui, "full")
    revision = page.evaluate("Editor.state.doc.revision")
    panel(page).get_by_label("Sujet", exact=True).fill("x" * 1001)
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message.error").last).to_have_text(
        "Un champ des métadonnées dépasse 1 000 caractères.")
    assert page.evaluate("Editor.state.doc.revision") == revision
    page.evaluate("""() => { const i = document.getElementById('structure-subject');
        i.value = 'a\\u0007b'; }""")
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message.error").last).to_contain_text("caractère invisible (retour à la ligne")
    assert page.evaluate("Editor.state.doc.revision") == revision
    texts = page.locator(".message").all_inner_texts()
    assert not any(re.search(r"\b(the|must|error)\b", t) for t in texts), texts


def test_panel_follows_another_operation_and_undo(page, ui):
    """Point 2: a page deleted by step 02 gives a new reading; Ctrl+Z gives the old one."""
    open_case(page, ui, "full")

    def page_count():
        ui.open_section(page, "Objets")
        panel(page).locator("summary", has_text="Détail du fichier").click()
        text = panel(page).locator("dl").inner_text()
        return re.search(r"Nombre de pages\n(\d+)", text).group(1)

    assert page_count() == "3"
    page.evaluate("""async () => {
        await Editor.api('/api/pages/delete', {json: {pages: [2]}});
        await Editor.refresh(); }""")
    expect(panel(page)).not_to_contain_text("Détail du contexte, page 3")
    assert page_count() == "2"
    undo_key(page, "Control+z")
    expect(panel(page)).to_contain_text("Détail du contexte, page 3")
    assert page_count() == "3"
