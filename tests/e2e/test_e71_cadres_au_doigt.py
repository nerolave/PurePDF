"""Step 71, points 1, 3 and 6: what the mouse moves or resizes, the finger moves or resizes.

Recipe: .claude/conv/editeur-pdf/recettes/71.md. The finger of Chromium (``has_touch`` and
``Input.dispatchTouchEvent``), through the helpers of ``test_e71_glisser_au_doigt``: a block of
« Image » moved and resized, a zone of « Zone à masquer » traced then resized by its handle, a
field of « Préparer » moved, a mark of « Cocher » moved, the width of the navigation pane pulled.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs, e29_pdfs, e51_pdfs
from fixtures import e02_pdfs as f2
from fixtures import e08_cocher_pdfs as f8
from test_e51_zone_a_masquer import redacts, screen_point, start_tool, wait_marks, word_rect
from test_e51_zone_a_masquer import open_doc as open_structure
from test_e71_glisser_au_doigt import centre, finger_page, open_doc, slide, tap  # noqa: F401


def test_a_finger_moves_and_resizes_a_block_of_image(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    ui.open_task(page, "Ajouter")
    with page.expect_file_chooser() as chooser:
        page.locator("#tool-image").click()
    chooser.value.set_files(files=[{"name": "logo.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()}])
    image = page.get_by_alt_text("Image à poser")
    expect(image).to_be_visible()
    before = image.bounding_box()
    a = centre(before)
    slide(page, a, (a[0] + 70, a[1] + 50))
    moved = image.bounding_box()
    assert moved["x"] > before["x"] + 50 and moved["y"] > before["y"] + 35, (before, moved)
    assert abs(moved["width"] - before["width"]) < 1
    a = centre(page.locator(".e03-resize").bounding_box())
    slide(page, a, (a[0] - 40, a[1]))
    smaller = image.bounding_box()
    assert smaller["width"] < moved["width"] - 25, (moved, smaller)


def test_a_finger_traces_a_zone_to_mask_and_resizes_it_by_its_handle(finger_page, ui):
    page = finger_page
    open_structure(page, ui, "texte.pdf", e51_pdfs.text_page())
    start_tool(page)
    rect = word_rect(0, e51_pdfs.SECRET)
    page.locator(".page-slot[data-page='0']").scroll_into_view_if_needed()
    a = screen_point(page, 0, rect.x0 - 3, rect.y0 - 3)
    b = screen_point(page, 0, rect.x1 + 3, rect.y1 + 3)
    slide(page, a, b)
    wait_marks(page, 1)
    first = redacts()[0][0]
    assert first.contains(rect), (first, rect)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    tap(page, *centre(page.locator(".cav-mark").bounding_box()))  # chosen: its handles show
    handle = page.locator(".cav-mark .cav-handle[data-h='se']")
    expect(handle).to_be_visible()
    right = screen_point(page, 0, 20, 0)[0] - screen_point(page, 0, 0, 0)[0]
    h = centre(handle.bounding_box())
    slide(page, h, (h[0] + right, h[1]))
    page.wait_for_function("(l) => Editor.state.doc.undo_label === l", arg="Redimensionnement d'une zone à masquer")
    wait_marks(page, 1)
    wider = redacts()[0][0]
    assert abs(wider.x1 - (first.x1 + 20)) <= 1.5 and abs(wider.x0 - first.x0) <= 1.5, (first, wider)


def test_a_finger_moves_a_field_of_preparer(finger_page, ui):
    page = finger_page
    open_doc(page, ui, e29_pdfs.no_field_pdf(), "case.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator('[role=group][aria-label="Partie du formulaire"]').get_by_role("button", name="Préparer", exact=True).click()
    page.locator('[role=toolbar][aria-label="Types de champ"]').get_by_role("button", name="Texte", exact=True).click()
    img = page.locator("#page-image").bounding_box()
    tap(page, img["x"] + 100, img["y"] + 100)
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    before = page.evaluate("Editor.api('/api/formprep/fields')")["fields"][0]["rect"]
    a = centre(page.locator("#formprep-layer .e29-field").bounding_box())
    slide(page, a, (a[0] + 60, a[1] + 40))
    page.wait_for_function("(r) => Editor.api('/api/formprep/fields').then(d => JSON.stringify(d.fields[0].rect) !== r)",
                           arg=__import__("json").dumps(before))
    after = page.evaluate("Editor.api('/api/formprep/fields')")["fields"][0]["rect"]
    assert after[0] > before[0] + 20 and after[1] > before[1] + 15, (before, after)
    assert abs((after[2] - after[0]) - (before[2] - before[0])) < 0.5


def test_a_finger_moves_a_mark_of_cocher(finger_page, ui):
    page = finger_page
    f2.open_doc(page, f8.form_pdf(0), "nature.pdf")
    page.wait_for_function("document.getElementById('page-image') && document.getElementById('page-image').complete")
    ui.command(page, "Cocher").click()
    expect(page.get_by_role("group", name="Outil Cocher")).to_be_visible()
    img = page.locator("#page-image").bounding_box()
    tap(page, img["x"] + img["width"] * 0.5, img["y"] + img["height"] * 0.85)
    mark = page.locator(".e08c-mark")
    expect(mark).to_have_count(1)
    before = mark.bounding_box()
    a = centre(before)
    slide(page, a, (a[0] + 60, a[1] - 30))
    after = mark.bounding_box()
    assert after["x"] > before["x"] + 40 and after["y"] < before["y"] - 20, (before, after)


def test_a_finger_pulls_the_width_of_the_navigation_pane(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    grip = page.locator(".e38-grip")
    expect(grip).to_be_visible()
    before = page.locator("#thumbnails").bounding_box()["width"]
    a = centre(grip.bounding_box())
    slide(page, a, (a[0] + 80, a[1]))
    page.wait_for_timeout(100)
    after = page.locator("#thumbnails").bounding_box()["width"]
    assert after > before + 50, (before, after)
