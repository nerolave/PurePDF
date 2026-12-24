"""Step 98: gestures that did nothing, or not what they showed: the column of thumbnails scrolls on
under a still pointer (08/B02), a long press of the finger shows the page taken (71/B02), a double
click of the kept painter paints once (24/B05), Maj+clic goes on from a plain click (33/B10)."""

from __future__ import annotations

from playwright.sync_api import expect

import test_e08_glisser as G
import test_e24_pinceau_page as e24
from fixtures import e33_pdfs as F
from test_e71_glisser_au_doigt import finger_page  # noqa: F401

SCROLL = "document.getElementById('thumbnails').scrollTop"


def test_the_column_scrolls_on_while_the_pointer_stays_at_its_edge(page):
    page.set_viewport_size({"width": 1024, "height": 420})
    G._open(page, 10)
    start = G._point(page, 1)
    nav = page.locator("#thumbnails").bounding_box()
    G._press(page, start)
    G._move(page, start, (start[0], nav["y"] + nav["height"] - 8))
    top = page.evaluate(SCROLL)
    page.wait_for_timeout(700)
    still = page.evaluate(SCROLL)
    assert still > top + 100, (top, still)
    # Échap ends the scroll with the drag, nothing moved
    page.keyboard.press("Escape")
    ended = page.evaluate(SCROLL)
    page.wait_for_timeout(300)
    assert page.evaluate(SCROLL) == ended
    page.mouse.up()
    assert page.evaluate("Editor.state.doc.modified") is False


def test_a_long_press_of_the_finger_shows_the_page_taken(finger_page):  # noqa: F811
    page = finger_page
    G._open(page, 5)
    x, y = G._point(page, 2)

    def touch(kind, points):
        page.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    marked = page.locator("#thumbnails .thumb.dragged")
    touch("touchStart", [{"x": x, "y": y, "id": 1}])
    page.wait_for_timeout(150)
    expect(marked).to_have_count(0)
    page.wait_for_timeout(500)
    expect(marked).to_have_count(1)
    expect(marked).to_have_attribute("data-page", "1")
    touch("touchEnd", [])
    expect(marked).to_have_count(0)
    assert page.evaluate("Editor.state.doc.modified") is False


def test_the_kept_painter_paints_a_word_double_clicked_once(page, ui):
    e24.open_doc(page, ui)
    e24.tool(page, ui, "Modifier le paragraphe")
    e24.open_block(page, 0, "Une phrase")
    e24.click_char(page, "Important", 3)
    e24.brush(page).dblclick()
    e24.click_char(page, "phrase", 2, clicks=2)
    page.wait_for_timeout(200)
    painted = e24.span(page, "phrase")
    assert painted["text"] == "phrase", e24.passages(page)
    page.keyboard.press("Control+z")
    assert e24.span(page, "phrase")["text"] != "phrase", "one Ctrl+Z gives the whole word back"


def test_maj_clic_goes_on_from_a_plain_click(page, server):
    F.open_pdf(page, server, F.fonts_pdf(), "polices.pdf", 1)
    words = F.words(page)
    expect(words.first).to_have_text("Facture")
    a, b = words.nth(0).bounding_box(), words.nth(2).bounding_box()
    page.mouse.click(a["x"] + 1, a["y"] + a["height"] / 2)
    assert page.evaluate("String(getSelection())") == ""
    page.keyboard.down("Shift")
    page.mouse.click(b["x"] + b["width"] - 1, b["y"] + b["height"] / 2)
    page.keyboard.up("Shift")
    got = "".join(page.evaluate("String(getSelection())").split())
    assert got == "".join("".join(words.all_inner_texts()[:3]).split()), got
