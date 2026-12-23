"""Step 03 from the page: signature image (recette 03, points 8, 11 and 16).

Signature, the file chooser of the browser, drag and resize of the image block,
Valider, Annuler, Échap, Ctrl+Z, then Enregistrer sous and the written file
read back by pymupdf.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs

BLOCK = ".e03-image"


def _open(page, ui, data=None, name="signature.pdf", pages=3):
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)


def _go(page, number):
    page.locator(f'.thumb[data-page="{number}"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", str(number))


def _pick(page, name, data, mime, *, ui):
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    assert "image/png" in (chooser.value.element.get_attribute("accept") or "")
    chooser.value.set_files(files=[{"name": name, "mimeType": mime, "buffer": data}])


def _drag(page, locator, dx, dy, at=(0.5, 0.5)):
    box = locator.bounding_box()
    x, y = box["x"] + box["width"] * at[0], box["y"] + box["height"] * at[1]
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2)
    page.mouse.move(x + dx, y + dy)
    page.mouse.up()


def _shown_rect(page):
    """Rectangle of the image block in points of the displayed page."""
    box = page.get_by_alt_text("Signature à poser").bounding_box()
    img = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = img["width"] / width
    return pymupdf.Rect((box["x"] - img["x"]) / s, (box["y"] - img["y"]) / s,
                        (box["x"] + box["width"] - img["x"]) / s,
                        (box["y"] + box["height"] - img["y"]) / s)


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def test_signature_moved_resized_validated_and_read_back(page, ui, tmp_path):
    _open(page, ui)
    expected = {}
    for number in (0, 1):
        _go(page, number)
        _pick(page, "signature.png", e03_pdfs.png_alpha(), "image/png", ui=ui)
        image = page.get_by_alt_text("Signature à poser")
        expect(image).to_be_visible()
        start = _shown_rect(page)
        _drag(page, image, -80, 50)
        moved = _shown_rect(page)
        assert moved.x0 < start.x0 - 40 and moved.y0 > start.y0 + 30
        _drag(page, page.get_by_label("Redimensionner"), 60, 0)
        grown = _shown_rect(page)
        assert grown.width > moved.width + 40
        assert abs(grown.width / grown.height - 2) < 0.03  # proportions of the 80 x 40 PNG
        expected[number] = grown
        page.locator(BLOCK).get_by_role("button", name="Valider").click()
        expect(page.locator(BLOCK)).to_have_count(0)
        expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature"
    target = tmp_path / "signe.pdf"
    _save_as(page, target)
    doc = pymupdf.open(target)
    for number, shown in expected.items():
        p = doc[number]
        found = p.get_image_rects(p.get_images()[0][0])[0] * p.rotation_matrix
        assert abs(found.x0 - shown.x0) <= 1 and abs(found.y0 - shown.y0) <= 1, (number, found, shown)
        assert abs(found.x1 - shown.x1) <= 1 and abs(found.y1 - shown.y1) <= 1, (number, found, shown)
        pix = p.get_pixmap(alpha=False)
        blue = pix.pixel(int(shown.x0 + shown.width / 4), int(shown.y0 + shown.height / 2))
        assert blue[2] > 200 and blue[0] < 60, (number, blue)  # left half on the left: straight


def test_cancel_and_escape_remove_the_image(page, ui):
    _open(page, ui)
    _pick(page, "s.jpg", e03_pdfs.jpeg_image(), "image/jpeg", ui=ui)
    expect(page.locator(BLOCK)).to_be_visible()
    page.locator(BLOCK).get_by_role("button", name="Annuler").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    _pick(page, "s.jpg", e03_pdfs.jpeg_image(), "image/jpeg", ui=ui)
    expect(page.locator(BLOCK)).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator("#doc-modified")).to_be_hidden()
    expect(page.locator("#btn-undo")).to_be_disabled()


def test_not_an_image_is_refused_in_french(page, ui):
    _open(page, ui)
    for name, data in (("faux.png", e03_pdfs.not_image()), ("casse.png", e03_pdfs.fake_png())):
        _pick(page, name, data, "image/png", ui=ui)
        expect(page.locator(".message.error").last).to_have_text(
            "Ce fichier n'est pas une image PNG ou JPEG lisible.")
        expect(page.locator(BLOCK)).to_have_count(0)
        # step 96: the window comes back, with what was written in it
        page.get_by_role("dialog", name="Signature").get_by_role("button", name="Annuler").click()
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_signature_undone_and_redone(page, ui):
    _open(page, ui)
    _pick(page, "s.jpg", e03_pdfs.jpeg_image(), "image/jpeg", ui=ui)
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator("#doc-modified")).to_be_visible()
    page.keyboard.press("Control+z")
    expect(page.locator("#doc-modified")).to_be_hidden()
    expect(page.get_by_role("button", name="Rétablir")).to_be_enabled()
    page.keyboard.press("Control+y")
    expect(page.locator("#doc-modified")).to_be_visible()
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature"
