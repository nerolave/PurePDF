"""Fix « signature nette » (human, 2026-11-27): a drawn signature is sharp in the PDF.

The drawing was sent as the pixels of the frame on the screen (560 x 200 CSS pixels): placed on
a page, then zoomed or printed, its edges showed their steps. The strokes are now drawn again,
at validation, several times finer than the screen, and that image is the one written.
"""

from __future__ import annotations

import math

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs

BLOCK = ".e03-image"
# the stroke below covers 0.8 of the frame, less than 448 px on the screen (560 px wide before step 96):
# three times finer at least
SHARP = 3 * 448


def _stroke(page, canvas, points):
    box = canvas.bounding_box()
    xs = [(box["x"] + box["width"] * px, box["y"] + box["height"] * py) for px, py in points]
    page.mouse.move(*xs[0])
    page.mouse.down()
    for x, y in xs[1:]:
        page.mouse.move(x, y, steps=4)
    page.mouse.up()


def _draw(page, ui, width="3"):
    ui.open_bytes(page, "signature.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "signature.pdf", 3)
    dialog = ui.signature_tab(page, "Dessiner")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Épaisseur").fill(width)
    canvas = dialog.get_by_label("Cadre de dessin")
    _stroke(page, canvas, [(0.1, 0.5), (0.3, 0.3), (0.5, 0.6), (0.7, 0.4), (0.9, 0.5)])
    shown = page.evaluate("(() => { const c = document.querySelector('canvas[aria-label=\"Cadre de dessin\"]');"
                          " return [c.width, c.height]; })()")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)
    expect(page.get_by_alt_text("Signature à poser")).to_be_visible()
    return shown


def test_the_drawn_signature_is_written_finer_than_the_screen(page, ui, tmp_path):
    _draw(page, ui)
    natural = page.evaluate("(() => { const i = document.querySelector('.e03-image img');"
                            " return [i.naturalWidth, i.naturalHeight]; })()")
    assert natural[0] >= SHARP, natural
    assert natural[0] / natural[1] > 2  # still cropped on the ink
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    target = tmp_path / "nette.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    doc = pymupdf.open(target)
    info = doc[0].get_images(full=True)[0]
    assert info[1] != 0  # the transparent background stays an /SMask
    assert info[2] >= SHARP, info  # width of the image written in the PDF
    rect = doc[0].get_image_rects(info[0])[0]
    assert info[2] / rect.width * 72 >= 400, (info[2], rect)  # dots per inch on the page


def test_the_fine_image_keeps_the_look_of_the_drawing(page, ui):
    """Same ink, same place: the fine image, brought back to the size of the screen, covers the
    pixels of the frame (no thicker, no thinner line, nothing moved)."""
    frame = _draw(page, ui, width="8")
    got = page.evaluate("""(async () => {
        const i = document.querySelector('.e03-image img');
        await i.decode();
        const c = document.createElement('canvas');
        c.width = i.naturalWidth; c.height = i.naturalHeight;
        const x = c.getContext('2d');
        x.drawImage(i, 0, 0);
        const d = x.getImageData(0, 0, c.width, c.height).data;
        let ink = 0, top = c.height, bottom = -1;
        for (let p = 0, n = 0; p < d.length; p += 4, n++) {
          if (d[p + 3] > 128) { ink++; const y = Math.floor(n / c.width); if (y < top) top = y; if (y > bottom) bottom = y; }
        }
        return { w: c.width, h: c.height, ink, top, bottom };
    })()""")
    # stroke of 0.8 of the width, 8 px thick, between 0.3 and 0.6 of the height: 0.3 of it + 8 px high
    w, h = frame
    k = got["w"] / (0.8 * w + 8 + 4)
    assert 3 <= k <= 5, (k, got, frame)
    assert 0.3 * h <= got["h"] / k <= 0.3 * h + 20, (got, k, frame)
    # the ink covers about (length of the line) x 8 px of the screen
    length = sum(math.hypot(0.2 * w, dy * h) for dy in (0.2, 0.3, 0.2, 0.1))
    assert length * 8 * 0.8 <= got["ink"] / (k * k) <= length * 8 * 1.25, (got, k, length)


_FRAME = """(() => {
    const c = document.querySelector('canvas[aria-label="Cadre de dessin"]');
    const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    let ink = 0, red = 0;
    for (let p = 0; p < d.length; p += 4) {
      if (d[p + 3] > 128) { ink++; if (d[p] > 170 && d[p + 1] < 70 && d[p + 2] < 70) red++; }
    }
    return { ink, red };
})()"""


def test_thickness_and_colour_show_at_once_on_the_drawing_made(page, ui):
    """Human, 2026-11-27: « Épaisseur » and « Couleur » change the signature already drawn, before
    « Valider », so that the choice is made on what is seen; the image posed is the one seen."""
    ui.open_bytes(page, "signature.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "signature.pdf", 3)
    dialog = ui.signature_tab(page, "Dessiner")
    dialog.get_by_label("Épaisseur").fill("2")
    _stroke(page, dialog.get_by_label("Cadre de dessin"), [(0.1, 0.5), (0.5, 0.3), (0.9, 0.5)])
    thin = page.evaluate(_FRAME)
    assert thin["ink"] > 0 and thin["red"] == 0, thin
    dialog.get_by_label("Épaisseur").fill("10")
    thick = page.evaluate(_FRAME)
    assert thick["ink"] > 3 * thin["ink"], (thin, thick)  # no new stroke: the same one, thicker
    dialog.get_by_title("Autre couleur").fill("#c81e1e")
    red = page.evaluate(_FRAME)
    assert red["red"] > 0.9 * red["ink"] and abs(red["ink"] - thick["ink"]) <= 0.05 * thick["ink"], (thick, red)
    dialog.get_by_label("Épaisseur").fill("4")
    assert page.evaluate(_FRAME)["ink"] < 0.6 * red["ink"]
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(page.get_by_alt_text("Signature à poser")).to_be_visible()
    posed = page.evaluate("""(async () => {
        const i = document.querySelector('.e03-image img');
        await i.decode();
        const c = document.createElement('canvas');
        c.width = i.naturalWidth; c.height = i.naturalHeight;
        const x = c.getContext('2d');
        x.drawImage(i, 0, 0);
        const d = x.getImageData(0, 0, c.width, c.height).data;
        let ink = 0, red = 0;
        for (let p = 0; p < d.length; p += 4) {
          if (d[p + 3] > 128) { ink++; if (d[p] > 170 && d[p + 1] < 70 && d[p + 2] < 70) red++; }
        }
        return { ink, red };
    })()""")
    assert posed["red"] > 0.9 * posed["ink"] > 0, posed
