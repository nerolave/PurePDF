"""Step 02, points 1, 9 and 10 in the page: rotate the selection or the whole document."""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f


def _rotations(page):
    return [p["rotation"] for p in f.doc_state(page)["pages"]]


def _image_is_landscape(page, locator):
    return page.wait_for_function(
        "(el) => el.complete && el.naturalWidth > el.naturalHeight", arg=locator.element_handle())


def test_rotate_selection_shows_it_and_reads_back(page, tmp_path):
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    f.thumb(page, 4).click(modifiers=["Control"])
    old_src = page.locator(".thumb img").nth(1).get_attribute("src")
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    f.wait_message(page, "success", "Rotation à droite de 2 pages")
    assert _rotations(page) == [0, 90, 0, 90, 0]
    # thumbnails and displayed page show the rotation, without reopening the document
    expect(page.locator(".thumb img").nth(1)).not_to_have_attribute("src", old_src)
    _image_is_landscape(page, page.locator(".thumb img").nth(1))
    _image_is_landscape(page, page.locator("#page-image"))
    assert page.evaluate("Editor.state.doc.name") == "doc.pdf"
    page.get_by_role("button", name="Tourner à gauche", exact=True).click()
    page.get_by_role("button", name="Tourner à gauche", exact=True).click()
    f.wait_message(page, "success", "Rotation à gauche")
    expect(page.locator("#doc-modified")).to_be_visible()
    assert _rotations(page) == [0, 270, 0, 270, 0]
    target = tmp_path / "turned.pdf"
    f.save_as(page, target)
    assert f.read_back(target) == (f.WORDS, [0, 270, 0, 270, 0])


def test_rotate_whole_document_in_one_gesture_and_four_turns(page, tmp_path):
    f.open_doc(page, f.rotated_pdf())
    page.get_by_label("Tourner toutes les pages").check()
    right = page.get_by_role("button", name="Tourner à droite", exact=True)
    right.click()
    f.wait_message(page, "success", "tout le document (3 pages)")
    assert _rotations(page) == [90, 180, 90]
    assert page.evaluate("Editor.state.selection") == [0]
    for expected in ([180, 270, 180], [270, 0, 270], [0, 90, 0]):
        right.click()
        page.wait_for_function("(r) => JSON.stringify(Editor.state.doc.pages.map(p => p.rotation)) === r",
                               arg=str(expected).replace(" ", ""))
    assert _rotations(page) == [0, 90, 0]
    target = tmp_path / "four.pdf"
    f.save_as(page, target)
    assert f.read_back(target) == (f.WORDS[:3], [0, 90, 0])


def test_rotation_undo_by_ctrl_z_and_button_redo_by_ctrl_y(page):
    f.open_doc(page, f.words_pdf())
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    f.wait_message(page, "success", "Rotation à droite")
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    page.wait_for_function("Editor.state.doc.pages[0].rotation === 180")
    page.locator("body").press("Control+z")
    page.wait_for_function("Editor.state.doc.pages[0].rotation === 90")
    page.get_by_role("button", name="Annuler", exact=True).click()
    page.wait_for_function("Editor.state.doc.pages[0].rotation === 0 && !Editor.state.doc.modified")
    page.locator("body").press("Control+y")
    page.wait_for_function("Editor.state.doc.pages[0].rotation === 90")
    assert _rotations(page) == [90, 0, 0, 0, 0]
