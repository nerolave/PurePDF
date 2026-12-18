"""Step 08, points 5, 6, 7 and 9 in Chromium: the menu of a thumbnail, the Delete key, buttons removed.

Point 5: a right click on a thumbnail opens the editor's menu (roles menu and menuitem), aimed at
the selection when the thumbnail is part of it, otherwise at that page alone, which it selects; a
right click elsewhere opens no such menu; Escape or a click elsewhere closes it changing nothing;
arrows and Enter drive it. Point 6: each entry does what the tool of step 02 does (rotation read
back in the PDF, same refusal to delete every page, "Sauvegarder dans un nouveau PDF" by the save
path of the extract, "Insérer un PDF après cette page"), and Ctrl+Z undoes it. Point 7: Delete,
the focus in the column, deletes the selection; elsewhere (a field of a dialog) it does nothing.
Point 9: "Extraire" and "Fusionner" are no longer in the toolbar.
The order and the rotations are read on the pages, written apart by the extract route.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_pdfs as f

ENTRIES = ["Tourner à gauche", "Tourner à droite", "Supprimer", "Enregistrer dans un nouveau PDF",
           "Insérer un PDF après cette page"]


def _open(page, count=5):
    f2.open_doc(page, f.named_pages_pdf(count), "lettres.pdf")
    expect(page.locator(".thumb")).to_have_count(count)


def _menu(page):
    return page.get_by_role("menu", name="Pages")


def _right_click(page, n):
    f2.thumb(page, n).click(button="right")
    expect(_menu(page)).to_be_visible()


def _entry(page, label):
    _menu(page).get_by_role("menuitem", name=label, exact=True).click()


def _rotations(page, folder):
    """Rotation of every page of the open document, read in a PDF written apart."""
    count = page.evaluate("Editor.api('/api/document').then(d => d.page_count)")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"rot_{len(list(folder.glob('rot_*.pdf')))}.pdf"
    page.evaluate("""([pages, path]) => Editor.api('/api/pages/extract',
                       {json: {pages, path, overwrite: true}, quiet: true})""",
                  [list(range(count)), str(target)])
    doc = pymupdf.open(target)
    try:
        return [p.rotation for p in doc]
    finally:
        doc.close()


def test_menu_entries_roles_and_closing_change_nothing(page, tmp_path):
    _open(page)
    rev = f.revision(page)
    # a right click outside the thumbnails opens no menu of the editor
    page.locator("#page-image").click(button="right")
    expect(_menu(page)).to_be_hidden()
    _right_click(page, 2)
    items = _menu(page).get_by_role("menuitem")
    # the names of the entries, without the key shown at the right of Supprimer (step 09, <kbd>)
    assert items.evaluate_all("els => els.map((e) => { const c = e.cloneNode(true); c.querySelectorAll('kbd').forEach((k) => k.remove()); return c.textContent.trim(); })") == ENTRIES
    for item, label in zip(items.all(), ENTRIES):
        expect(item).to_have_accessible_name(label)
    # opened on a page outside the selection: that page alone, selected
    assert page.evaluate("[Editor.state.page, Editor.state.selection]") == [1, [1]]
    expect(_menu(page).get_by_role("menuitem", name="Tourner à gauche")).to_be_focused()
    page.keyboard.press("Escape")
    expect(_menu(page)).to_be_hidden()
    expect(f2.thumb(page, 2)).to_be_focused()
    _right_click(page, 3)
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    expect(_menu(page)).to_be_hidden()
    assert f.revision(page) == rev and not f2.doc_state(page)["modified"]
    assert f.order_by_api(page, tmp_path / "o") == list("ABCDE")


def test_rotate_aims_at_the_selection_or_at_the_page_alone(page, tmp_path):
    _open(page)
    f2.thumb(page, 2).click()
    f2.thumb(page, 4).click(modifiers=["Control"])
    _right_click(page, 4)   # part of the selection: both pages
    _entry(page, "Tourner à droite")
    f2.wait_message(page, "success", "Rotation à droite de 2 pages")
    assert _rotations(page, tmp_path) == [0, 90, 0, 90, 0]
    _right_click(page, 5)   # outside: page 5 alone, selected
    assert page.evaluate("Editor.state.selection") == [4]
    _entry(page, "Tourner à gauche")
    f2.wait_message(page, "success", "Rotation à gauche de 1 page")
    assert _rotations(page, tmp_path) == [0, 90, 0, 90, 270]
    page.locator("body").press("Control+z")
    page.wait_for_function("Editor.state.doc.redo_label === 'Rotation des pages'")
    assert _rotations(page, tmp_path) == [0, 90, 0, 90, 0]
    page.locator("body").press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")
    assert _rotations(page, tmp_path) == [0] * 5


def test_menu_driven_by_the_keyboard_deletes_then_ctrl_z(page, tmp_path):
    _open(page)
    _right_click(page, 3)
    page.keyboard.press("ArrowUp")   # wraps to the last entry
    expect(_menu(page).get_by_role("menuitem", name="Insérer un PDF après cette page")).to_be_focused()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    expect(_menu(page).get_by_role("menuitem", name="Supprimer")).to_be_focused()
    page.keyboard.press("Enter")
    f2.wait_message(page, "success", "1 page supprimée")
    expect(_menu(page)).to_be_hidden()
    assert f.order_by_api(page, tmp_path / "o") == list("ABDE")
    page.locator("body").press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")
    assert f.order_by_api(page, tmp_path / "o") == list("ABCDE")


def test_delete_every_page_by_the_menu_is_refused(page, tmp_path):
    _open(page, 2)
    f2.thumb(page, 1).click()
    f2.thumb(page, 2).click(modifiers=["Control"])
    rev = f.revision(page)
    _right_click(page, 1)
    _entry(page, "Supprimer")
    f2.wait_message(page, "error", "Un document garde au moins une page")
    assert f.revision(page) == rev and f.order_by_api(page, tmp_path / "o") == ["A", "B"]


def test_save_to_a_new_pdf_writes_the_pages_aimed_at(page, tmp_path):
    _open(page)
    f2.thumb(page, 4).click()
    f2.thumb(page, 2).click(modifiers=["Control"])
    _right_click(page, 2)
    _entry(page, "Enregistrer dans un nouveau PDF")
    expect(page.get_by_label("Chemin du fichier")).to_have_value("lettres_extrait.pdf")
    out = tmp_path / "nouveau.pdf"
    f2.answer_path(page, out)
    f2.wait_message(page, "success", "2 pages enregistrées dans " + str(out))
    assert f.names_of(out) == ["B", "D"]
    state = f2.doc_state(page)
    assert state["page_count"] == 5 and not state["modified"] and not state["can_undo"]


def test_insert_a_pdf_after_the_last_page_aimed_at(page, tmp_path):
    _open(page)
    f2.thumb(page, 1).click()
    f2.thumb(page, 2).click(modifiers=["Control"])
    _right_click(page, 1)
    with page.expect_file_chooser() as chooser:
        _entry(page, "Insérer un PDF après cette page")
    chooser.value.set_files(files=[{"name": "s.pdf", "mimeType": "application/pdf", "buffer": f2.source_pdf()}])
    f2.wait_message(page, "success", "2 pages insérées après la page 2")
    assert f.order_by_api(page, tmp_path / "o") == ["A", "B", "?", "?", "C", "D", "E"]
    out = tmp_path / "inserted.pdf"
    f2.save_as(page, out)
    assert f2.read_back(out)[0][2:4] == ["xenon", "yucca"]
    page.locator("body").press("Control+z")
    expect(page.locator(".thumb")).to_have_count(5)


def test_delete_key_in_the_column_and_inert_elsewhere(page, tmp_path):
    _open(page)
    f2.thumb(page, 2).click()
    expect(f2.thumb(page, 2)).to_be_focused()
    page.keyboard.press("Delete")
    f2.wait_message(page, "success", "1 page supprimée")
    assert f.order_by_api(page, tmp_path / "o") == list("ACDE")
    # the column keeps the focus: a second press deletes the page now selected
    page.keyboard.press("Delete")
    page.wait_for_function("Editor.state.doc.page_count === 3")
    assert f.order_by_api(page, tmp_path / "o") == list("ADE")
    rev = f.revision(page)
    # a field of a dialog: Delete edits the field, never the pages
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    field = page.get_by_label("Chemin du fichier")
    field.fill("abc")
    field.press("Home")
    field.press("Delete")
    expect(field).to_have_value("bc")
    page.locator("#save-dialog .dlg-f").get_by_role("button", name="Fermer", exact=True).click()
    # a checkbox of the toolbar: focus out of the column
    page.get_by_label("Tourner toutes les pages").focus()
    page.keyboard.press("Delete")
    page.wait_for_timeout(300)
    assert f.revision(page) == rev and f2.doc_state(page)["page_count"] == 3


def test_extract_and_merge_buttons_removed(page):
    _open(page)
    # Since step 09 the group Pages is the panel of the task Pages of the rail.
    labels = page.evaluate("""Array.from(document.querySelectorAll('#extra-tools .task-cmds[data-task="pages"] .cmd'))
                              .map(b => b.getAttribute('aria-label'))""")
    assert labels == ["Tourner à gauche", "Tourner à droite", "Supprimer", "Insérer un PDF", "Présentation"]
    for gone in ["Extraire", "Fusionner"]:
        expect(page.get_by_role("button", name=gone, exact=True)).to_have_count(0)
