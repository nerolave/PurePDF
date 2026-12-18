"""Step 72, point 3, overlay.js: a block of « Image » moved or resized by a finger, then given up by a
second finger, is back as it was before the first finger, and nothing is written.

Recipe: .claude/conv/editeur-pdf/recettes/72.md, point 3: when a second finger lands, the gesture of
one finger in progress stops « sans rien poser, déplacer ni sélectionner de plus ». The rule of the
step: a mouseup marked noTap gives back the state of before the gesture, by the place kept at the
press, never by replaying the way back to the press (which, past an edge of the page or a bound of
the size, lands elsewhere). The fingers are Chromium's (``Input.dispatchTouchEvent``).
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e71_glisser_au_doigt import centre, finger_page, open_doc  # noqa: F401
from test_e72_b07_un_cadre_de_texte_pousse_au import _one_then_two
from test_e72_pincer import zoom


def _image_block(page, ui):
    ui.open_task(page, "Ajouter")
    with page.expect_file_chooser() as chooser:
        page.locator("#tool-image").click()
    chooser.value.set_files(files=[{"name": "logo.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()}])
    image = page.get_by_alt_text("Image à poser")
    expect(image).to_be_visible()
    return image


def _box(page):
    """The block in fractions of its page, which the zoom does not change."""
    return page.evaluate("""() => {
        const b = document.querySelector('.e03-block').getBoundingClientRect();
        const p = document.querySelector(".page-slot[data-page='0']").getBoundingClientRect();
        return [(b.left - p.left) / p.width, (b.top - p.top) / p.height, b.width / p.width, b.height / p.height];
    }""")


def _same(a, b):
    return all(abs(x - y) < 0.005 for x, y in zip(a, b))


def test_a_block_of_image_pushed_past_the_edge_then_given_up_goes_back(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    image = _image_block(page, ui)
    label = page.evaluate("Editor.state.doc.undo_label")
    before = _box(page)
    s = page.locator(".page-slot[data-page='0']").bounding_box()
    a = centre(image.bounding_box())
    # precondition, read apart: the push passes the left edge of the page
    assert a[0] - 400 < s["x"], (a, s)
    zoom0 = zoom(page)
    _one_then_two(page, a, (a[0] - 400, a[1] + 10))
    assert zoom(page) > zoom0 * 1.5, (zoom0, zoom(page))
    after = _box(page)
    assert _same(before, after), (before, after)
    # nothing written: the block is still pending, the history unchanged
    expect(page.locator(".e03-block")).to_have_count(1)
    assert page.evaluate("Editor.state.doc.undo_label") == label


def test_a_block_of_image_shrunk_past_its_least_size_then_given_up_keeps_its_size(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    _image_block(page, ui)
    label = page.evaluate("Editor.state.doc.undo_label")
    before = _box(page)
    a = centre(page.locator(".e03-resize").bounding_box())
    zoom0 = zoom(page)
    # far past the least size of the block, which the handle stops at
    _one_then_two(page, a, (a[0] - 400, a[1]))
    assert zoom(page) > zoom0 * 1.5, (zoom0, zoom(page))
    after = _box(page)
    assert _same(before, after), (before, after)
    expect(page.locator(".e03-block")).to_have_count(1)
    assert page.evaluate("Editor.state.doc.undo_label") == label
