"""Signature at zoom 200 %: the image and its bar Valider / Annuler open out of sight.

Defect (step 03, closing ergonomics pass): in a 1024 x 700 window, zoom 200 %, the
viewer scrolled to the top of the page, Signature then a PNG: the image is put in
the middle of the page, below the visible part of the viewer, and its bar is put
"above the block" but still below the viewer. The user sees nothing happen.

Expected (recette 03, point 8: the chosen image appears on the displayed page, with
Valider and Annuler; B03: the bar of a block stays inside the visible viewer): after
the image is chosen, the image and its Valider button are inside the visible part
of the viewer, whatever the zoom and the scroll.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs


def _inside(box, view):
    return (box["x"] >= view["left"] - 0.5 and box["y"] >= view["top"] - 0.5
            and box["x"] + box["width"] <= view["right"] + 0.5
            and box["y"] + box["height"] <= view["bottom"] + 0.5)


def test_signature_chosen_at_zoom_200_is_shown_with_its_bar(page, ui):
    page.set_viewport_size({"width": 1024, "height": 700})
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    while page.evaluate("Editor.state.zoom") < 2 - 1e-6:
        page.locator("#btn-zoom-in").click()
    expect(page.locator("#zoom-factor")).to_have_text("200 %")
    page.evaluate("document.getElementById('viewer').scrollTop = 0")
    # Precondition, read on the decor: the page is taller than the viewer at this zoom.
    assert page.evaluate("document.getElementById('viewer').scrollHeight"
                         " > document.getElementById('viewer').clientHeight * 1.5")
    assert page.evaluate("document.getElementById('viewer').scrollTop") == 0

    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "sig.png", "mimeType": "image/png",
                                    "buffer": e03_pdfs.png_alpha()}])
    image = page.get_by_alt_text("Signature à poser")
    expect(image).to_be_attached()
    page.wait_for_timeout(300)

    view = page.evaluate("""() => {
        const v = document.getElementById('viewer');
        const r = v.getBoundingClientRect();
        const left = r.left + v.clientLeft, top = r.top + v.clientTop;
        return {left, top, right: left + v.clientWidth, bottom: top + v.clientHeight};
    }""")
    valider = page.locator(".e03-image").get_by_role("button", name="Valider")
    image_box, valider_box = image.bounding_box(), valider.bounding_box()
    assert _inside(image_box, view) and _inside(valider_box, view), (
        "image or Valider out of the visible viewer", view, image_box, valider_box)
