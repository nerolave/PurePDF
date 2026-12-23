"""The bar of a block (Valider, Annuler) stays in the visible viewer (B03, whole category).

Step 09 (recette point 9): the bar of a text block is in the panel (« Mise en forme »):
its Valider and Annuler are checked visible in the panel, in the window, and never
over the block; the bar of a signature block stays on the page, checked as before.

Text block clicked at the right and bottom edges of the visible page, at
1280 x 900, at 1024 x 700 and at zoom 200 %; signature block dragged to the
bottom right corner. The block itself stays where it was clicked.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs


def _visible_viewer(page):
    return page.evaluate("""(() => { const v = document.getElementById('viewer');
        const r = v.getBoundingClientRect();
        const left = r.left + v.clientLeft, top = r.top + v.clientTop;
        return {left, top, right: left + v.clientWidth, bottom: top + v.clientHeight}; })()""")


def _assert_formatting_buttons_visible(page, block):
    """Valider and Annuler of a text block: in the panel, inside the window, never over the block."""
    side = page.locator("#side").bounding_box()
    win = page.viewport_size
    # the part of the block one sees: its box clipped by the visible viewer that scrolls it
    box, v = block.bounding_box(), _visible_viewer(page)
    x0, y0 = max(box["x"], v["left"]), max(box["y"], v["top"])
    x1, y1 = min(box["x"] + box["width"], v["right"]), min(box["y"] + box["height"], v["bottom"])
    zone = {"x": x0, "y": y0, "width": max(0, x1 - x0), "height": max(0, y1 - y0)}
    bar = page.locator("#side").get_by_role("toolbar", name="Mise en forme du texte")
    wrong = {}
    for name in ("Valider", "Annuler"):
        button = bar.get_by_role("button", name=name, exact=True)
        expect(button).to_be_visible()
        b = button.bounding_box()
        inside = (side["x"] <= b["x"] and b["x"] + b["width"] <= side["x"] + side["width"]
                  and 0 <= b["y"] and b["y"] + b["height"] <= win["height"])
        over = (b["x"] < zone["x"] + zone["width"] and zone["x"] < b["x"] + b["width"]
                and b["y"] < zone["y"] + zone["height"] and zone["y"] < b["y"] + b["height"])
        if not inside or over:
            wrong[name] = b
    assert not wrong, f"outside the panel {side} or over the block {zone}: {wrong}"


def _assert_buttons_visible(page, block):
    v = _visible_viewer(page)
    outside = {}
    for name in ("Valider", "Annuler"):
        b = block.get_by_role("button", name=name).bounding_box()
        if (b["x"] < v["left"] or b["x"] + b["width"] > v["right"]
                or b["y"] < v["top"] or b["y"] + b["height"] > v["bottom"]):
            outside[name] = b
    assert not outside, f"outside the viewer {v}: {outside}"


def _corner(page):
    """A point near the bottom right corner of the visible part of the page."""
    img = page.locator("#page-image").bounding_box()
    v = _visible_viewer(page)
    return (min(img["x"] + img["width"], v["right"]) - 6, min(img["y"] + img["height"], v["bottom"]) - 6)


@pytest.mark.parametrize("size,zoom", [((1280, 900), 1), ((1024, 700), 1), ((1024, 700), 2)])
def test_text_block_at_the_bottom_right_corner(page, ui, size, zoom):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    while page.evaluate("Editor.state.zoom") < zoom:
        page.locator("#btn-zoom-in").click()
    ui.command(page, "Texte").click()
    x, y = _corner(page)
    img = page.locator("#page-image").bounding_box()
    page.mouse.click(x, y)
    block = page.locator(".e03-text")
    expect(block).to_be_visible()
    # The block stays where clicked on the page (the viewer may scroll to show the field).
    area = page.get_by_label("Texte à ajouter").bounding_box()
    now = page.locator("#page-image").bounding_box()
    assert abs((area["x"] - now["x"]) - (x - img["x"])) <= 2
    assert abs((area["y"] - now["y"]) - (y - img["y"])) <= 2
    page.keyboard.type("Coin")
    _assert_formatting_buttons_visible(page, block)


def test_signature_block_dragged_to_the_bottom_right_corner(page, ui):
    page.set_viewport_size({"width": 1024, "height": 700})
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "s.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()}])
    image = page.get_by_alt_text("Signature à poser")
    expect(image).to_be_visible()
    box = image.bounding_box()
    x, y = _corner(page)
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(x - box["width"] / 2, y - box["height"] / 2, steps=4)
    page.mouse.up()
    moved = image.bounding_box()
    assert moved["x"] + moved["width"] > x - 10 and moved["y"] + moved["height"] > y - 10, moved
    _assert_buttons_visible(page, page.locator(".e03-image"))
