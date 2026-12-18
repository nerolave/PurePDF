"""Step 30, B01 from the page: a PDF made by the Editor with a Date field tells no JavaScript.

Recette 30, preamble and point 10: the standard formats the Editor writes (``AFDate_FormatEx``,
``AFNumber_Format`` and their keystrokes) are applied by the Editor itself, so « Remplir » does not
show the notice « Ce PDF contient du JavaScript ». The path of a user: « Préparer », the type Date,
a click on the page, « Remplir »: no notice; Enregistrer sous, the saved file opened again: no
notice; a PDF that carries any other script still shows it (as on main, test_e08).
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs, e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
LIST = "#panel-form .e03-form"
NOTICE = "#messages .message.warning"
JS_TEXT = "Ce PDF contient du JavaScript"


def _until(page, expr, arg=None, timeout=10.0):
    for _ in range(int(timeout * 10)):
        if page.evaluate(expr, arg):
            return
        page.wait_for_timeout(100)
    raise RuntimeError(f"precondition: still false after {timeout} s: {expr}")


def _open(page, ui, data, name):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    ui.open_task(page, "Formulaire")


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return box["x"] + x * s, box["y"] + y * s


def _notices(page) -> list[str]:
    return [t for t in page.locator(NOTICE).all_inner_texts() if JS_TEXT in t]


def _remplir_shows(page, name):
    """« Remplir » with the list of the panel drawn, then the time the notice would take."""
    page.locator(MODE).get_by_role("button", name="Remplir", exact=True).click()
    expect(page.locator(LIST).get_by_label(name, exact=True)).to_be_visible()
    page.wait_for_timeout(800)


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    for _ in range(100):
        if path.exists():
            return
        page.wait_for_timeout(100)
    raise RuntimeError(f"precondition: the file {path} is saved")


def test_a_date_field_made_by_the_editor_shows_no_javascript_notice(page, ui, tmp_path):
    _open(page, ui, e29_pdfs.no_field_pdf(), "sans-champ.pdf")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator(TYPES).get_by_role("button", name="Date", exact=True).click()
    page.mouse.click(*_at(page, 100, 100))
    _until(page, "() => Editor.api('/api/formprep/fields').then(d => d.fields.some(f => f.name === 'Date1'))")
    fields = page.evaluate("Editor.api('/api/formprep/fields')")["fields"]
    if [f["props"]["format"]["type"] for f in fields if f["name"] == "Date1"] != ["date"]:
        raise RuntimeError(f"precondition: Date1 carries the date format, read {fields}")
    page.keyboard.press("Escape")
    _remplir_shows(page, "Date1")
    assert page.evaluate("Editor.api('/api/overlay/fields')")["javascript"] is False
    assert _notices(page) == []
    # saved, then the file opened again: a new opening, told again if it held a script
    saved = tmp_path / "date.pdf"
    _save_as(page, saved)
    _open(page, ui, saved.read_bytes(), "date-rouvert.pdf")
    _remplir_shows(page, "Date1")
    assert page.evaluate("Editor.api('/api/overlay/fields')")["javascript"] is False
    assert _notices(page) == []


def test_a_pdf_with_another_script_still_shows_the_notice(page, ui):
    # control: the same path on a PDF whose field carries a calculation besides its format
    _open(page, ui, e08_formulaires_pdfs.javascript_calc_pdf(), "calcul.pdf")
    _remplir_shows(page, "total")
    assert page.evaluate("Editor.api('/api/overlay/fields')")["javascript"] is True
    expect(page.locator(NOTICE, has_text=JS_TEXT)).to_have_count(1)
