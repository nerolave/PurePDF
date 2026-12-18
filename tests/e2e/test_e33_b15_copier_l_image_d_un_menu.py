"""Step 33, defect B15: « Copier l'image » of a menu opened before a change of the document
can copy another image.

The defect: in app/static/selection.js, the command of the menu asks the image by the index
it had at the revision of the menu, with the revision of the moment of the click; nothing
closes the menu when the revision changes. Ctrl+Z pressed while the focus is in the menu
undoes an operation under it.

Expected: the image copied is the one the menu was opened on, or nothing (the menu closed by
the change, or the copy refused): never another image of the page. Real gestures: a page
deleted by the menu of its thumbnail, a right click on the image of the page now first (the
form XObject image, 40 x 30), Ctrl+Z in the menu (page 1 of images first again, its first
image a JPEG of 80 x 60), then « Copier l'image » if the menu is still there.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as F2
from fixtures import e33_pdfs as F

FORM_IMAGE = (170, 180)   # centre of the image of the form XObject (page 2 of images_pdf), points


def test_copier_l_image_after_an_undo_never_copies_another_image(page, server):
    F.open_pdf(page, server, F.images_pdf(), "images.pdf", 4)
    F2.thumb(page, 1).click(button="right")
    menu_pages = page.get_by_role("menu", name="Pages")
    expect(menu_pages).to_be_visible()
    menu_pages.get_by_role("menuitem", name="Supprimer", exact=True).click()
    expect(page.locator(".thumb")).to_have_count(3)
    F.wait_layer(page, 0)
    before = page.evaluate("Editor.state.doc.revision")

    F.clear_clipboard(page)
    F.right_click(page, 0, *FORM_IMAGE)
    expect(F.menu(page).get_by_role("menuitem", name="Copier l'image")).to_be_focused()
    page.keyboard.press("Control+z")
    expect(page.locator(".thumb")).to_have_count(4)
    page.wait_for_function("r => Editor.state.doc.revision !== r", arg=before)
    F.wait_layer(page, 0)

    entry = F.menu(page).get_by_role("menuitem", name="Copier l'image")
    if entry.is_visible():
        entry.click()
        page.wait_for_timeout(1500)
    got = F.read_clipboard(page)
    if "image/png" in got:
        assert got["image/png"][:2] == [40, 30], f"another image was copied: {got['image/png']}"
