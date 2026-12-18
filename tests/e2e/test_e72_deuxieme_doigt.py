"""Step 72, point 3: a second finger stops the gesture of the first, which lays, moves and selects nothing.

Recipe: .claude/conv/editeur-pdf/recettes/72.md. One finger starts a gesture of a module (traces a
zone to mask, moves a block of « Image », selects words, pushes the page under « Main »), then a
second finger lands and the two pinch: the zoom changes, and the gesture of the first finger is
given up, nothing laid, moved or selected by it. Two fingers put together under « Texte » lay no
case. The fingers of Chromium, as in ``test_e72_pincer``.
"""

from __future__ import annotations

import math

from playwright.sync_api import expect

from fixtures import e03_pdfs, e51_pdfs
from fixtures import e33_pdfs as F
from test_e51_zone_a_masquer import redacts, screen_point, start_tool, wait_marks, word_rect
from test_e51_zone_a_masquer import open_doc as open_structure
from test_e71_glisser_au_doigt import centre, finger_page, open_doc  # noqa: F401
from test_e72_pincer import pinch, touches, viewer_centre, zoom


def one_then_two(page, a, b, gap: float = 120, spread: float = 260) -> None:
    """A finger put at ``a`` and slid to ``b``; a second finger lands ``gap`` pixels to the right of
    ``b``; the two part to ``spread`` pixels; all are lifted."""
    touches(page, "touchStart", [a])
    for k in range(1, 9):
        touches(page, "touchMove", [(a[0] + (b[0] - a[0]) * k / 8, a[1] + (b[1] - a[1]) * k / 8)])
        page.wait_for_timeout(16)
    second = (b[0] + gap, b[1])
    touches(page, "touchStart", [b, second])
    for k in range(1, 11):
        d = (spread - gap) * k / 10 / 2
        touches(page, "touchMove", [(b[0] - d, b[1]), (second[0] + d, second[1])])
        page.wait_for_timeout(20)
    touches(page, "touchEnd", [])
    page.wait_for_timeout(300)


def test_a_zone_to_mask_being_traced_is_given_up_when_a_second_finger_lands(finger_page, ui):
    page = finger_page
    open_structure(page, ui, "texte.pdf", e51_pdfs.text_page())
    start_tool(page)
    rect = word_rect(0, e51_pdfs.SECRET)
    page.locator(".page-slot[data-page='0']").scroll_into_view_if_needed()
    a = screen_point(page, 0, rect.x0 - 3, rect.y0 - 3)
    b = screen_point(page, 0, rect.x1 + 3, rect.y1 + 3)
    one_then_two(page, a, b)
    assert zoom(page) > 1.5, zoom(page)
    page.wait_for_timeout(300)
    wait_marks(page, 0)
    assert redacts() == [[]], redacts()


def test_a_block_of_image_being_moved_goes_back_when_a_second_finger_lands(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    ui.open_task(page, "Ajouter")
    with page.expect_file_chooser() as chooser:
        page.locator("#tool-image").click()
    chooser.value.set_files(files=[{"name": "logo.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()}])
    image = page.get_by_alt_text("Image à poser")
    expect(image).to_be_visible()

    def place():
        """The block in fractions of its page, which the zoom does not change."""
        return page.evaluate("""() => {
            const i = document.querySelector("img[alt='Image à poser']").getBoundingClientRect();
            const p = document.querySelector(".page-slot[data-page='0']").getBoundingClientRect();
            return [(i.left - p.left) / p.width, (i.top - p.top) / p.height, i.width / p.width];
        }""")

    before = place()
    a = centre(image.bounding_box())
    one_then_two(page, a, (a[0] + 60, a[1] + 40))
    assert zoom(page) > 1.5, zoom(page)
    after = place()
    assert all(abs(x - y) < 0.005 for x, y in zip(before, after)), (before, after)


def test_two_fingers_under_texte_lay_no_case(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    ui.command(page, "Texte").click()
    pinch(page, viewer_centre(page), 100, 220)
    assert zoom(page) > 2, zoom(page)
    page.wait_for_timeout(300)
    expect(page.get_by_label("Texte à ajouter")).to_have_count(0)
    assert page.evaluate("Editor.state.doc.undo_label") in (None, "")


def test_words_being_selected_are_given_up_when_a_second_finger_lands(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")
    F.wait_layer(page, 0)
    words = F.words(page)
    first, last = words.nth(0), words.nth(2)
    expect(first).to_be_visible()
    a, b = first.bounding_box(), last.bounding_box()
    one_then_two(page, (a["x"] + 1, a["y"] + a["height"] / 2), (b["x"] + b["width"] - 1, b["y"] + b["height"] / 2))
    assert zoom(page) > 1.5, zoom(page)
    assert page.evaluate("String(window.getSelection())").strip() == ""


def test_under_main_a_second_finger_stops_the_push_and_the_two_pinch(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    page.locator("#btn-main").click()
    expect(page.locator("#btn-main")).to_have_attribute("aria-pressed", "true")
    slot = page.locator(".page-slot[data-page='0']")
    c = viewer_centre(page)
    a, b = (c[0] - 60, c[1] + 40), (c[0] - 60, c[1])   # the first finger pushes the page up 40 px
    touches(page, "touchStart", [a])
    for k in range(1, 9):
        touches(page, "touchMove", [(a[0], a[1] + (b[1] - a[1]) * k / 8)])
        page.wait_for_timeout(16)
    box = slot.bounding_box()
    mid = (b[0] + 60, b[1])
    fx, fy = (mid[0] - box["x"]) / box["width"], (mid[1] - box["y"]) / box["height"]
    touches(page, "touchStart", [b, (b[0] + 120, b[1])])
    for k in range(1, 11):
        d = 70 * k / 10
        touches(page, "touchMove", [(b[0] - d, b[1]), (b[0] + 120 + d, b[1])])
        page.wait_for_timeout(20)
    touches(page, "touchEnd", [])
    page.wait_for_timeout(200)
    assert abs(zoom(page) - 260 / 120) < 0.05, zoom(page)
    # the push stopped: the point between the fingers stayed under them, the hand moved nothing more
    now = slot.bounding_box()
    point = (now["x"] + fx * now["width"], now["y"] + fy * now["height"])
    assert math.hypot(point[0] - mid[0], point[1] - mid[1]) < 4, (point, mid)
    expect(page.locator("#btn-main")).to_have_attribute("aria-pressed", "true")
