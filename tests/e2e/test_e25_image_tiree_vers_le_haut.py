"""Step 25, check of B22 (03/B16): an image or a drawn signature posed by drags towards the top left.

The engine refuses an inverted image rectangle since B22. The review could not confirm that
the page always sends a rectangle the right way round when the human drags from the bottom
right towards the top left (``blockRect`` of ``app/static/overlay.js``), on a straight page
and on the pages rotated by 90 and 270 of ``e03_pdfs.pages_pdf``, where the corners of the
shown block are not those of the page.

Expected: the image, then a signature drawn from the bottom right to the top left, both moved
from their bottom right corner towards the top left and resized by a pull of their handle
past their top left corner, are posed (« Signature ajoutée. »), no refusal; the saved file
holds them, each in a rectangle the right way round inside its page.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs

BLOCK = ".e03-image"


def _drag(page, locator, dx, dy, at=(0.5, 0.5)):
    box = locator.bounding_box()
    x, y = box["x"] + box["width"] * at[0], box["y"] + box["height"] * at[1]
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=4)
    page.mouse.move(x + dx, y + dy, steps=4)
    page.mouse.up()


def _towards_the_top_left_and_pose(page):
    block = page.locator(BLOCK)
    expect(block).to_be_visible()
    _drag(page, block.locator("img").first, -60, -40, at=(0.95, 0.95))
    _drag(page, block.get_by_label("Redimensionner"), -400, -300)
    block.get_by_role("button", name="Valider").click()
    expect(block).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    expect(page.locator(".message.error")).to_have_count(0)


def test_image_and_drawing_dragged_towards_the_top_left_are_posed(page, ui, tmp_path):
    ui.open_bytes(page, "signature.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "signature.pdf", 3)
    for number in (0, 1, 2):
        page.locator(f'.thumb[data-page="{number}"]').click()
        expect(page.locator("#page-image")).to_have_attribute("data-page", str(number))

        dialog = ui.signature_tab(page, "Image")
        with page.expect_file_chooser() as chooser:
            dialog.get_by_role("button", name="Poser la signature seule").click()
        chooser.value.set_files(files=[{"name": "s.png", "mimeType": "image/png",
                                        "buffer": e03_pdfs.png_alpha()}])
        _towards_the_top_left_and_pose(page)

        dialog = ui.signature_tab(page, "Dessiner")
        canvas = dialog.get_by_label("Cadre de dessin")
        box = canvas.bounding_box()
        page.mouse.move(box["x"] + box["width"] * 0.9, box["y"] + box["height"] * 0.9)
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] * 0.1, box["y"] + box["height"] * 0.1, steps=8)
        page.mouse.up()
        dialog.get_by_role("button", name="Poser la signature seule").click()
        _towards_the_top_left_and_pose(page)

    target = tmp_path / "signe.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    doc = pymupdf.open(target)
    for number in (0, 1, 2):
        p = doc[number]
        rects = [r for xref, *_ in p.get_images() for r in p.get_image_rects(xref)]
        assert len(rects) == 2, (number, rects)
        for r in rects:
            assert r.x0 < r.x1 and r.y0 < r.y1, (number, r)
            assert p.mediabox.contains(r), (number, r, p.mediabox)
