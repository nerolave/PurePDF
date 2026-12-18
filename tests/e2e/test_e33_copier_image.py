"""Step 33, recette points 8 to 11: the menu of the right click on an image of the page.

« Copier l'image » puts the image of the file, at its own resolution, as PNG in the real
clipboard of the browser of the test (read by navigator.clipboard.read): its size and its
transparency are read back from the clipboard. « Enregistrer l'image sous… » downloads it in
the browser. The images are those of tests/fixtures/e33_pdfs.py (images_pdf).
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e33_pdfs as F

# page 1 of images_pdf: (centre of the image in points, size in the file, transparency)
PAGE1 = {
    "jpeg": ((150, 160), (80, 60), False),
    "png_alpha": ((364, 148), (64, 48), True),
    "cmyk": ((122, 340), (50, 40), False),
    "inline": ((360, 350), (4, 2), False),
}


def copy_image_at(page, n: int, x: float, y: float) -> list:
    F.clear_clipboard(page)
    F.right_click(page, n, x, y)
    assert F.menu_items(page)[:2] == ["Copier l'image", "Enregistrer l'image sous…"]
    F.menu(page).get_by_role("menuitem", name="Copier l'image").click()
    got = F.read_clipboard(page, "image/png")
    expect(page.get_by_text("Image copiée.").first).to_be_visible()
    return got["image/png"]


def go_to(page, n: int) -> None:
    page.get_by_role("button", name=f"Page {n + 1}", exact=True).click()
    page.wait_for_function("n => Editor.state.page === n", arg=n)
    F.wait_layer(page, n)


@pytest.mark.parametrize("kind", list(PAGE1))
def test_copier_l_image_puts_the_image_of_the_file_in_the_clipboard(page, server, kind):
    """Points 8 and 9: a JPEG, a PNG with transparency (kept), a CMYK image (turned into RGB),
    an inline image: each at its size in the file, not the capture of the screen."""
    F.open_pdf(page, server, F.images_pdf(), "images.pdf", 4)
    (x, y), size, alpha = PAGE1[kind]
    width, height, has_alpha = copy_image_at(page, 0, x, y)
    assert (width, height) == size
    assert has_alpha == alpha


def test_an_image_in_a_form_xobject_and_a_scanned_page(page, server):
    """Point 8: an image drawn by a form XObject, and a page that is a scan."""
    F.open_pdf(page, server, F.images_pdf(), "images.pdf", 4)
    go_to(page, 1)
    assert copy_image_at(page, 1, 170, 180)[:2] == [40, 30]
    go_to(page, 3)
    assert copy_image_at(page, 3, 150, 100)[:2] == [625, 417]


def test_stacked_images_the_one_on_top_first_then_the_next(page, server):
    """Point 8: two images at the same place: the one drawn on top first; a new right click at
    the same place reaches the one under it, and the menu says so."""
    F.open_pdf(page, server, F.images_pdf(), "images.pdf", 4)
    go_to(page, 2)
    assert copy_image_at(page, 2, 172, 200)[:2] == [30, 30]
    F.clear_clipboard(page)
    F.right_click(page, 2, 172, 200)
    expect(F.menu(page).locator(".sel-note")).to_have_text(
        "Image 2 sur 2 à cet endroit\u00a0: un autre clic droit passe à la suivante.")
    F.menu(page).get_by_role("menuitem", name="Copier l'image").click()
    assert F.read_clipboard(page, "image/png")["image/png"][:2] == [70, 70]
    # a third right click there comes back to the one on top
    F.right_click(page, 2, 172, 200)
    expect(F.menu(page).locator(".sel-note")).to_have_text(
        "Image 1 sur 2 à cet endroit\u00a0: un autre clic droit passe à la suivante.")


def test_enregistrer_l_image_sous_downloads_it_with_its_name(page, server):
    """Point 10: in the browser, a download named <nom>_page<N>_image<M>, .jpg for a JPEG,
    .png for the others, with the data of the file."""
    F.open_pdf(page, server, F.images_pdf(), "photos.pdf", 4)
    names = []
    for kind, ext in (("jpeg", ".jpg"), ("png_alpha", ".png")):
        (x, y), size, alpha = PAGE1[kind]
        F.right_click(page, 0, x, y)
        with page.expect_download() as info:
            F.menu(page).get_by_role("menuitem", name="Enregistrer l'image sous…").click()
        download = info.value
        names.append(download.suggested_filename)
        data = open(download.path(), "rb").read()
        pix = pymupdf.Pixmap(data)
        assert (pix.width, pix.height) == size
        assert data.startswith(b"\xff\xd8" if ext == ".jpg" else b"\x89PNG")
    assert names == ["photos_page1_image1.jpg", "photos_page1_image2.png"]


def test_away_from_images_and_text_the_menu_offers_the_whole_text_only(page, server):
    """Point 8: elsewhere on the page, only « Copier tout le texte du document »."""
    F.open_pdf(page, server, F.images_pdf(), "images.pdf", 4)
    F.right_click(page, 0, 500, 700)
    assert F.menu_items(page) == ["Copier tout le texte du document"]


def test_the_menu_closes_by_escape_a_click_elsewhere_and_a_scroll(page, server):
    """Point 11: Échap, a click elsewhere, a scroll close it; the focus comes back."""
    F.open_pdf(page, server, F.images_pdf(), "images.pdf", 4)
    menu = F.menu(page)
    F.right_click(page, 0, 150, 160)
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    F.right_click(page, 0, 150, 160)
    page.mouse.click(5, 300)
    expect(menu).to_be_hidden()
    F.right_click(page, 0, 150, 160)
    box = page.locator("#viewer").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, 300)
    expect(menu).to_be_hidden()


def test_the_menu_is_walked_by_the_keyboard(page, server):
    """Point 11: the first entry has the focus; arrows, Home, End move it; Entrée runs it."""
    F.open_pdf(page, server, F.images_pdf(), "images.pdf", 4)
    F.clear_clipboard(page)
    F.right_click(page, 0, 150, 160)
    menu = F.menu(page)
    expect(menu.get_by_role("menuitem", name="Copier l'image")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(menu.get_by_role("menuitem", name="Enregistrer l'image sous…")).to_be_focused()
    page.keyboard.press("End")
    expect(menu.get_by_role("menuitem", name="Copier tout le texte du document")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(menu.get_by_role("menuitem", name="Copier l'image")).to_be_focused()
    page.keyboard.press("ArrowUp")
    page.keyboard.press("Home")
    page.keyboard.press("Enter")
    expect(menu).to_be_hidden()
    assert F.read_clipboard(page, "image/png")["image/png"][:2] == [80, 60]


def test_a_document_that_forbids_copying_copies_its_image(page, server):
    """Point 7 bis: the image of a document whose permissions forbid copying is copied."""
    F.open_pdf(page, server, F.no_copy_pdf(), "interdit.pdf", 1)
    assert copy_image_at(page, 0, 172, 275)[:2] == [60, 45]
