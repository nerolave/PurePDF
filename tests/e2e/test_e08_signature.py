"""Step 08 from the page, Chromium: the three signatures (recette 08, points 10 to 14).

« Signature » opens a window of three tabs Image, Dessiner, Saisir son nom (step 09,
formerly a menu); the drawing is made
with page.mouse on the frame, the name typed in a handwriting font; each one is
moved by its block, validated, undone and redone, then written by Enregistrer
sous and read back by pymupdf. window.EditorSignature.open({page, rect}), the
entry of the form signature field, fits the signature in its rectangle. The new
routes answer a bad input by a French refusal, never a 500.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs

BLOCK = ".e03-image"


def _open(page, ui, name="signature.pdf"):
    ui.open_bytes(page, name, e03_pdfs.pages_pdf())
    ui.wait_open(page, name, 3)


def _window(page, *, ui):
    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_be_visible()
    return dialog


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def _stroke(page, canvas, points):
    box = canvas.bounding_box()
    xs = [(box["x"] + box["width"] * px, box["y"] + box["height"] * py) for px, py in points]
    page.mouse.move(*xs[0])
    page.mouse.down()
    for x, y in xs[1:]:
        page.mouse.move(x, y, steps=4)
    page.mouse.up()


def _draw(page, color="#c81e1e", *, ui):
    dialog = ui.signature_tab(page, "Dessiner")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Couleur", exact=True).fill(color)
    dialog.get_by_label("Épaisseur").fill("8")
    _stroke(page, dialog.get_by_label("Cadre de dessin"),
            [(0.1, 0.5), (0.3, 0.3), (0.5, 0.6), (0.7, 0.4), (0.9, 0.5)])
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)
    expect(page.get_by_alt_text("Signature à poser")).to_be_visible()


def _unrotated(page, shown):
    """A rectangle of the displayed page in points of the unrotated page (derotation of the page)."""
    m = pymupdf.Matrix(*page.evaluate("Editor.state.doc.pages[Editor.state.page].derotation"))
    return pymupdf.Rect(shown) * m


def _shown_rect(page, locator):
    box = locator.bounding_box()
    img = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = img["width"] / width
    return pymupdf.Rect((box["x"] - img["x"]) / s, (box["y"] - img["y"]) / s,
                        (box["x"] + box["width"] - img["x"]) / s, (box["y"] + box["height"] - img["y"]) / s)


def test_menu_offers_the_three_ways_and_closes(page, ui):
    """Step 09: the menu became the window « Signature »; its tabs are the three ways, in the
    order of the menu, walked by the arrows; Échap and « Fermer » close it without writing."""
    _open(page, ui)
    dialog = _window(page, ui=ui)
    tabs = dialog.get_by_role("tablist", name="Type de signature").get_by_role("tab")
    expect(tabs).to_have_text(["Image", "Dessiner", "Saisir son nom"])
    drawing = dialog.get_by_role("tab", name="Dessiner", exact=True)
    expect(drawing).to_be_focused()
    expect(drawing).to_have_attribute("aria-selected", "true")
    page.keyboard.press("ArrowLeft")
    expect(tabs.first).to_be_focused()
    expect(tabs.first).to_have_attribute("aria-selected", "true")
    page.keyboard.press("ArrowLeft")
    expect(tabs.last).to_be_focused()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.locator("#tool-signature")).to_be_focused()
    dialog = _window(page, ui=ui)
    dialog.get_by_role("button", name="Fermer", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_image_is_the_path_of_step_03(page, ui, tmp_path):
    _open(page, ui)
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "s.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()}])
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature"


def test_drawn_signature_empty_refused_then_drawn_posed_and_read_back(page, ui, tmp_path):
    _open(page, ui)
    dialog = ui.signature_tab(page, "Dessiner")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(page.locator(".message.error").last).to_have_text(
        "Le cadre est vide\u00a0: tracez votre signature avant de la poser.")
    expect(dialog).to_be_visible()
    _stroke(page, dialog.get_by_label("Cadre de dessin"), [(0.2, 0.5), (0.8, 0.5)])
    dialog.get_by_role("button", name="Effacer").click()
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(page.locator(".message.error").last).to_have_text(
        "Le cadre est vide\u00a0: tracez votre signature avant de la poser.")
    dialog.get_by_role("button", name="Annuler").click()
    expect(dialog).to_have_count(0)
    assert page.evaluate("Editor.state.doc.can_undo") is False

    _draw(page, "#c81e1e", ui=ui)
    image = page.get_by_alt_text("Signature à poser")
    ratio = page.evaluate("(() => { const i = document.querySelector('.e03-image img');"
                          " return i.naturalWidth / i.naturalHeight; })()")
    assert ratio > 2  # cropped on the ink: a wide stroke, not the whole 560 x 200 frame
    box = image.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2 - 40, box["y"] + box["height"] / 2 + 60, steps=3)
    page.mouse.up()
    shown = _shown_rect(page, image)
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature dessinée"
    page.keyboard.press("Control+z")
    expect(page.locator("#doc-modified")).to_be_hidden()
    page.keyboard.press("Control+y")
    expect(page.locator("#doc-modified")).to_be_visible()

    target = tmp_path / "dessin.pdf"
    _save_as(page, target)
    doc = pymupdf.open(target)
    p = doc[0]
    info = p.get_images(full=True)[0]
    assert info[1] != 0  # smask
    found = p.get_image_rects(info[0])[0]
    assert abs(found.x0 - shown.x0) <= 1 and abs(found.y1 - shown.y1) <= 1, (found, shown)
    pix = p.get_pixmap(alpha=False)
    background = pymupdf.open(stream=e03_pdfs.pages_pdf(), filetype="pdf")[0].get_pixmap(alpha=False)
    corner = (int(found.x0 + 1), int(found.y0 + 1))
    assert pix.pixel(*corner) == background.pixel(*corner)
    reds = [pix.pixel(x, y) for x in range(int(found.x0), int(found.x1))
            for y in range(int(found.y0), int(found.y1))]
    assert any(abs(r - 200) < 30 and g < 70 and b < 70 for r, g, b in reds)


def test_typed_name_in_a_handwriting_font_posed_and_read_back(page, ui, tmp_path):
    _open(page, ui)
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    dialog = ui.signature_tab(page, "Saisir son nom")
    select = dialog.get_by_label("Police")
    expect(select.locator("option")).to_have_text([f["family"] for f in fonts])
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(page.locator(".message.error").last).to_have_text("Le nom est vide\u00a0: saisissez-le avant de poser la signature.")
    chosen = fonts[-1]
    select.select_option(chosen["id"])
    dialog.get_by_label("Couleur", exact=True).fill("#1e3cc8")
    dialog.get_by_label("Nom", exact=True).fill("Jeanne Martin")
    preview = dialog.get_by_label("Aperçu")
    expect(preview).to_have_text("Jeanne Martin")
    assert chosen["family"] in preview.evaluate("e => getComputedStyle(e).fontFamily")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)
    name = page.get_by_label("Nom à poser")
    expect(name).to_have_text("Jeanne Martin")
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature tapée"
    page.keyboard.press("Control+z")
    expect(page.locator("#doc-modified")).to_be_hidden()
    page.keyboard.press("Control+y")
    expect(page.locator("#doc-modified")).to_be_visible()
    target = tmp_path / "nom.pdf"
    _save_as(page, target)
    p = pymupdf.open(target)[0]
    assert "Jeanne Martin" in p.get_text().replace("\xa0", " ")
    spans = [s for b in p.get_text("dict")["blocks"] for line in b.get("lines", [])
             for s in line["spans"] if "Jeanne" in s["text"]]
    assert spans and spans[0]["color"] == 0x1E3CC8
    family = chosen["family"].replace(" ", "").lower()
    assert spans[0]["font"].split("+")[-1].replace(" ", "").replace("-", "").lower().startswith(family)


def test_character_missing_from_the_font_is_refused_and_the_block_stays(page, ui):
    _open(page, ui)
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    dialog = ui.signature_tab(page, "Saisir son nom")
    dialog.get_by_label("Nom", exact=True).fill("Nom 中文")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.error").last).to_contain_text("n'a pas ces caractères")
    expect(page.locator(BLOCK)).to_be_visible()
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_editor_signature_open_fits_the_signature_in_the_rectangle(page, ui, tmp_path):
    _open(page, ui)
    rect = [300, 200, 500, 260]
    assert page.evaluate(f"window.EditorSignature.open({{page: 1, rect: {rect}}})") is True
    expect(page.locator("#page-image")).to_have_attribute("data-page", "1")
    tabs = page.get_by_role("dialog", name="Signature").get_by_role("tab")
    expect(tabs).to_have_text(["Image", "Dessiner", "Saisir son nom"])
    dialog = ui.signature_tab(page, "Dessiner", opened=True)
    _stroke(page, dialog.get_by_label("Cadre de dessin"), [(0.1, 0.4), (0.5, 0.7), (0.9, 0.3)])
    dialog.get_by_role("button", name="Poser la signature seule").click()
    shown = _unrotated(page, _shown_rect(page, page.get_by_alt_text("Signature à poser")))
    assert page.evaluate("Editor.state.doc.pages[1].rotation") != 0  # the rotated page of the fixture
    with_target = pymupdf.Rect(rect)
    assert with_target.contains(pymupdf.Rect(shown.x0 + 1, shown.y0 + 1, shown.x1 - 1, shown.y1 - 1)), shown
    assert abs(shown.width - 200) < 2 or abs(shown.height - 60) < 2, shown  # fitted, not smaller
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    target = tmp_path / "champ.pdf"
    _save_as(page, target)
    p = pymupdf.open(target)[1]
    found = p.get_image_rects(p.get_images()[0][0])[0]
    assert pymupdf.Rect(299, 199, 501, 261).contains(found), found
    for bad in ("{page: 9, rect: [0, 0, 10, 10]}", "{page: 0, rect: [0, 0, 1]}",
                "{page: 0, rect: [0, 0, Infinity, 1]}", "{}"):
        assert page.evaluate(f"window.EditorSignature.open({bad})") is False


def test_editor_signature_open_typed_name_in_the_rectangle(page, ui):
    _open(page, ui)
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    rect = [100, 400, 400, 440]
    assert page.evaluate(f"window.EditorSignature.open({{page: 0, rect: {rect}}})") is True
    dialog = ui.signature_tab(page, "Saisir son nom", opened=True)
    dialog.get_by_label("Nom", exact=True).fill("Paul")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    shown = _unrotated(page, _shown_rect(page, page.locator(BLOCK).locator(".e08-typed-text")))
    assert pymupdf.Rect(99, 399, 401, 441).contains(shown), shown
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    words = page.evaluate("Editor.api('/api/document')")  # document still open
    assert words["undo_label"] == "Ajout d'une signature tapée"


BAD_BODIES = [
    ("/api/overlay/signature-drawing", "{page: 0, rect: [0, 0, 10, 10], png: 'data:image/jpeg;base64,AAAA'}"),
    ("/api/overlay/signature-drawing", "{page: 0, rect: [0, 0, 1e309, 10], png: 'x'}"),
    ("/api/overlay/signature-drawing", "{page: 0, rect: 'abc', png: []}"),
    ("/api/overlay/signature-drawing", "{page: 1e400, rect: [0, 0, 10, 10], png: {}}"),
    ("/api/overlay/signature-text", "{page: 0, x: 10, y: 10, text: '', font: 'win:segoesc.ttf', size: 20, color: '#000000'}"),
    ("/api/overlay/signature-text", "{page: 0, x: 10, y: 10, text: 'a', font: 'win:arial.ttf', size: 20, color: '#000000'}"),
    ("/api/overlay/signature-text", "{page: 0, x: 10, y: 10, text: 'a'.repeat(500), font: 'win:segoesc.ttf', size: 20, color: '#000000'}"),
    ("/api/overlay/signature-text", "{page: 0, x: 1e300, y: [], text: {}, font: 3, size: 'a', color: null}"),
]


@pytest.mark.parametrize("path,body", BAD_BODIES)
def test_bad_inputs_refused_in_french_never_500(page, ui, path, body):
    _open(page, ui)
    result = page.evaluate(
        f"Editor.api('{path}', {{json: {body}, quiet: true}}).then(() => null, (e) => [e.status, e.code])")
    assert result is not None and 400 <= result[0] < 500, result
    assert page.evaluate("Editor.state.doc.can_undo") is False
