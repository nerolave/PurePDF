"""Step 48, from the page (Chromium): the style kept of « Texte » and the command « Image ».

Point 7: a new case of « Texte » takes the font, size and colour of the last case validated,
kept across launches in style_texte.json of the preferences (never in mentions.json); for a case
of several styles, the style of its first word; « Réinitialiser le style » brings Helvetica 12
black back, says so, and removes the file. A damaged style_texte.json never blocks « Texte ».

Point 8: the command « Image » of Ajouter lays a PNG or a JPEG without the window « Signature »,
in the same block to validate, with the same refusals (not an image, too big); such an image is
never kept as a signature, even when « Garder cette signature » was ticked before.

The store is the folder of the preferences of the test (fixture _preferences_file); the images
are built by the fixtures.
"""

from __future__ import annotations

import json

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e27_pinceau_texte import arm, bar, lay

BLOCK = ".e03-image"
FORMAT = '#side [role=toolbar][aria-label="Mise en forme du texte"]'


def _open(page, ui):
    ui.open_bytes(page, "style.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "style.pdf", 3)


def _click_page(page, fx=0.25, fy=0.3):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)


def _validate(page):
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".e03-text")).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def _reload(page):
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    page.wait_for_function("!!Editor.state.doc && !!document.getElementById('mm-open')")


def _wait_file(page, path):
    for _ in range(50):  # the style is written just after « Valider »
        if path.exists():
            return
        page.wait_for_timeout(100)


def _style(prefs):
    return prefs.parent / "style_texte.json"


# ---- point 7 --------------------------------------------------------------------------------

def test_texte_starts_in_helvetica_12_black_then_remembers_its_last_style(page, ui, _preferences_file, tmp_path):
    store = _style(_preferences_file)
    _open(page, ui)
    ui.command(page, "Texte").click()
    _click_page(page)
    area = page.get_by_label("Texte à ajouter")
    expect(page.get_by_label("Police")).to_have_value("helv")
    expect(page.get_by_label("Taille")).to_have_value("12")
    expect(page.get_by_label("Couleur", exact=True)).to_have_value("#000000")
    area.fill("Premier")
    _validate(page)
    assert not store.exists()  # the default style of a first launch is not written

    _click_page(page, 0.25, 0.5)
    page.get_by_label("Texte à ajouter").fill("Deuxième")
    page.get_by_label("Police").select_option(label="Times")
    page.get_by_label("Taille").fill("20")
    page.get_by_label("Couleur", exact=True).fill("#1e40af")
    _validate(page)
    _wait_file(page, store)
    assert json.loads(store.read_text(encoding="utf-8")) == {"font": "tiro", "size": 20.0, "color": "#1e40af"}
    assert not (_preferences_file.parent / "mentions.json").exists()  # the style is never there

    _reload(page)
    page.wait_for_function("window.EditorTexte && window.EditorTexte.choice.font === 'tiro'")
    ui.command(page, "Texte").click()
    _click_page(page, 0.25, 0.7)
    expect(page.get_by_label("Police")).to_have_value("tiro")
    expect(page.get_by_label("Taille")).to_have_value("20")
    expect(page.get_by_label("Couleur", exact=True)).to_have_value("#1e40af")
    page.get_by_label("Texte à ajouter").fill("Troisième")
    _validate(page)
    target = tmp_path / "style.pdf"
    _save_as(page, target)
    spans = {s["text"].strip(): s for b in pymupdf.open(target)[0].get_text("dict")["blocks"]
             for line in b.get("lines", []) for s in line["spans"]}
    assert "Times" in spans["Troisième"]["font"] and abs(spans["Troisième"]["size"] - 20) <= 0.5
    assert spans["Troisième"]["color"] == 0x1E40AF
    assert "Helvetica" in spans["Premier"]["font"] and abs(spans["Premier"]["size"] - 12) <= 0.5


def test_a_case_of_several_styles_hands_on_the_style_of_its_first_word(page, ui, _preferences_file):
    store = _style(_preferences_file)
    _open(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Un deux")
    bar(page).get_by_label("Taille").fill("18")  # no selection: the whole case
    field = case.get_by_role("textbox", name="Texte à ajouter")
    field.press("End")
    field.press("Control+g")
    field.press_sequentially(" trois")  # bold, the first words not
    bar(page).get_by_label("Taille").fill("18")
    _validate(page)
    _wait_file(page, store)
    assert json.loads(store.read_text(encoding="utf-8"))["size"] == 18.0
    case = lay(page, 0.2, 0.5, "Suite")
    expect(bar(page).get_by_label("Taille")).to_have_value("18")
    expect(bar(page).get_by_role("button", name="Gras", exact=True)).to_have_attribute("aria-pressed", "false")


def test_reset_style_brings_helvetica_12_black_back_and_removes_the_file(page, ui, _preferences_file):
    store = _style(_preferences_file)
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"font": "cour", "size": 30, "color": "#aa0000"}), encoding="utf-8")
    _reload_without_doc(page)
    page.wait_for_function("window.EditorTexte && window.EditorTexte.choice.font === 'cour'")
    _open(page, ui)
    ui.open_task(page, "Ajouter")
    reset = page.locator("#side").get_by_role("button", name="Réinitialiser le style", exact=True)
    reset.click()
    expect(page.locator(".message.success").last).to_contain_text("Helvetica 12, noir")
    assert not store.exists()
    ui.command(page, "Texte").click()
    _click_page(page)
    expect(page.get_by_label("Police")).to_have_value("helv")
    expect(page.get_by_label("Taille")).to_have_value("12")
    expect(page.get_by_label("Couleur", exact=True)).to_have_value("#000000")


def _reload_without_doc(page):
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")


def test_a_damaged_style_file_leaves_texte_in_its_default_style(page, ui, _preferences_file):
    store = _style(_preferences_file)
    store.parent.mkdir(parents=True, exist_ok=True)
    for content in (b"", b"{broken", b'{"font": "helv", "size": "huge", "color": "#000000"}'):
        store.write_bytes(content)
        _reload_without_doc(page)
        if not page.evaluate("!!Editor.state.doc"):
            _open(page, ui)
        ui.command(page, "Texte").click()
        _click_page(page)
        expect(page.get_by_label("Taille")).to_have_value("12")
        page.get_by_label("Texte à ajouter").fill("Encore")
        _validate(page)


# ---- point 8 --------------------------------------------------------------------------------

def _choose(page, ui, name, mime, data):
    # « Image » is also the name of a way of signing under « Signature »: the command by its id
    ui.open_task(page, "Ajouter")
    with page.expect_file_chooser() as chooser:
        page.locator("#tool-image").click()
    chooser.value.set_files(files=[{"name": name, "mimeType": mime, "buffer": data}])


def test_image_command_lays_a_png_and_a_jpeg_without_the_signature_window(page, ui, _preferences_file, tmp_path):
    _open(page, ui)
    for name, mime, data in (("logo.png", "image/png", e03_pdfs.png_alpha()),
                             ("photo.jpg", "image/jpeg", e03_pdfs.jpeg_image())):
        _choose(page, ui, name, mime, data)
        expect(page.get_by_role("dialog", name="Signature")).to_have_count(0)
        image = page.get_by_alt_text("Image à poser")
        expect(image).to_be_visible()
        block = page.locator(BLOCK)
        revision = page.evaluate("Editor.state.doc.revision")
        expect(block.locator(".e03-resize")).to_have_count(1)  # the same block as a signature
        assert page.evaluate("Editor.state.doc.revision") == revision  # nothing written before « Valider »
        block.get_by_role("button", name="Valider").click()
        expect(block).to_have_count(0)
        expect(page.locator(".message.success").last).to_have_text("Image ajoutée.")
    target = tmp_path / "images.pdf"
    _save_as(page, target)
    assert len(pymupdf.open(target)[0].get_images()) == 2
    # never kept as a signature
    assert not (_preferences_file.parent / "signature_gardee.json").exists()
    assert page.evaluate("Editor.api('/api/signature-gardee')")["signature"] is None


def test_image_command_never_keeps_even_with_the_box_ticked_before(page, ui, _preferences_file):
    _open(page, ui)
    dialog = ui.signature_tab(page, "Dessiner")
    dialog.get_by_label("Garder cette signature pour les prochaines fois").check()
    dialog.get_by_role("button", name="Annuler").click()
    _choose(page, ui, "logo.png", "image/png", e03_pdfs.png_alpha())
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Image ajoutée.")
    assert sorted(p.name for p in _preferences_file.parent.glob("signature_gardee*") if p.suffix != ".lock") == []


def test_image_command_refuses_what_is_not_an_image_and_a_too_big_one(page, ui):
    _open(page, ui)
    _choose(page, ui, "faux.png", "image/png", e03_pdfs.not_image())
    expect(page.locator(".message.error").last).to_contain_text("n'est pas une image PNG ou JPEG")
    expect(page.locator(BLOCK)).to_have_count(0)
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (20 * 1024 * 1024 + 16)
    _choose(page, ui, "lourde.png", "image/png", big)
    expect(page.locator(".message.error").last).to_contain_text("dépasse 20 Mo")
    expect(page.locator(BLOCK)).to_have_count(0)
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_image_command_needs_a_document_and_lives_in_ajouter(page, ui):
    ui.open_task(page, "Ajouter")
    button = page.locator("#tool-image")
    expect(button).to_be_disabled()
    assert ui.task_of_command(page, "Image") == "Ajouter"
    _open(page, ui)
    expect(button).to_be_enabled()
