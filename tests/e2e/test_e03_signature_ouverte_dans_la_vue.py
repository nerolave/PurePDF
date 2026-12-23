"""Category of B20: the signature block opens inside the visible part of the displayed page.

Whatever the zoom, the page shown (straight or rotated) and the scroll of the viewer
(top, bottom, right), the image chosen by Signature and its Valider button are inside
the visible viewer, and the image validated is written at the rectangle of the block
(recette 03, points 8 and 9).
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs

VIEW = """() => {
    const v = document.getElementById('viewer');
    const r = v.getBoundingClientRect();
    const left = r.left + v.clientLeft, top = r.top + v.clientTop;
    return {left, top, right: left + v.clientWidth, bottom: top + v.clientHeight};
}"""


def _inside(box, view):
    return (box["x"] >= view["left"] - 0.5 and box["y"] >= view["top"] - 0.5
            and box["x"] + box["width"] <= view["right"] + 0.5
            and box["y"] + box["height"] <= view["bottom"] + 0.5)


@pytest.mark.parametrize("zoom, number, scroll", [
    (3, 1, "bottom"),       # page rotated by 90, scrolled to its end
    (4, 2, "right"),        # page rotated by 270, scrolled right and halfway down
    (1.5, 0, "bottom"),     # straight page, smaller zoom
])
def test_signature_opens_in_view(page, ui, tmp_path, zoom, number, scroll):
    page.set_viewport_size({"width": 1024, "height": 700})
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    page.locator(f'.thumb[data-page="{number}"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", str(number))
    while page.evaluate("Editor.state.zoom") < zoom - 1e-6:
        page.locator("#btn-zoom-in").click()
    expect(page.locator("#zoom-factor")).to_have_text(f"{round(zoom * 100)} %")
    page.wait_for_timeout(200)
    # Step 12: the pages follow one another in a column; the scroll goes to the end (or the
    # middle) of the page shown, no longer of the whole viewer, which ends on the last page.
    if scroll == "bottom":
        page.evaluate("(() => { const v = document.getElementById('viewer');"
                      " const s = document.getElementById('page-image').parentNode;"
                      " v.scrollTop = s.offsetTop + s.offsetHeight - v.clientHeight; })()")
    else:
        page.evaluate("(() => { const v = document.getElementById('viewer');"
                      " const s = document.getElementById('page-image').parentNode;"
                      " v.scrollLeft = v.scrollWidth; v.scrollTop = s.offsetTop + s.offsetHeight / 2 - v.clientHeight / 2; })()")
    page.wait_for_timeout(400)   # the most visible page stays the page shown
    expect(page.locator("#page-image")).to_have_attribute("data-page", str(number))
    moved = page.evaluate("(() => { const v = document.getElementById('viewer');"
                          " return [v.scrollLeft, v.scrollTop]; })()")
    assert moved[1] > 0 and (scroll == "bottom" or moved[0] > 0), moved  # the decor scrolled

    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "sig.png", "mimeType": "image/png",
                                    "buffer": e03_pdfs.png_alpha()}])
    image = page.get_by_alt_text("Signature à poser")
    expect(image).to_be_attached()
    page.wait_for_timeout(300)

    view = page.evaluate(VIEW)
    valider = page.locator(".e03-image").get_by_role("button", name="Valider")
    image_box, valider_box = image.bounding_box(), valider.bounding_box()
    assert _inside(image_box, view) and _inside(valider_box, view), (
        "image or Valider out of the visible viewer", view, image_box, valider_box)

    img = page.locator("#page-image").bounding_box()
    s = img["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    shown = pymupdf.Rect((image_box["x"] - img["x"]) / s, (image_box["y"] - img["y"]) / s,
                         (image_box["x"] + image_box["width"] - img["x"]) / s,
                         (image_box["y"] + image_box["height"] - img["y"]) / s)
    valider.click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    target = tmp_path / "signe.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    p = pymupdf.open(target)[number]
    found = p.get_image_rects(p.get_images()[0][0])[0] * p.rotation_matrix
    assert max(abs(found.x0 - shown.x0), abs(found.y0 - shown.y0),
               abs(found.x1 - shown.x1), abs(found.y1 - shown.y1)) <= 1, (found, shown)
