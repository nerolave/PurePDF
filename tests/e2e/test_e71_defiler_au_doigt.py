"""Step 71, points 4, 5 and 7: the finger orders the thumbnails, the hand scrolls, the rest scrolls.

Recipe: .claude/conv/editeur-pdf/recettes/71.md. The finger of Chromium (``has_touch`` and
``Input.dispatchTouchEvent``), through the helpers of ``test_e71_glisser_au_doigt``:

* point 4: a long press then a slide on a thumbnail moves the page; a short slide scrolls the
  column and moves nothing;
* point 5: under « Main », a slide scrolls the document both ways;
* point 7: with « Sélectionner » (the tool at rest), a slide off the words scrolls the page and
  selects nothing; a tap on a thumbnail still shows its page.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e01_pdfs
from test_e71_glisser_au_doigt import centre, finger_page, open_doc, slide, tap  # noqa: F401

PAGES = 12


def _long_pdf() -> bytes:
    doc = pymupdf.open()
    for i in range(PAGES):
        doc.new_page().insert_text((72, 100), f"Feuille{i + 1}", fontsize=20)
    return doc.tobytes()


def _order() -> list[str]:
    with document.locked() as doc:
        return [p.get_text().split()[0] for p in doc]


def _scroll(page, selector):
    return page.evaluate("(s) => { const v = document.querySelector(s); return [v.scrollLeft, v.scrollTop]; }", selector)


def _settle(page) -> None:
    """Until the fling a slide may leave has stopped: the page area still for 300 ms."""
    last = None
    for _ in range(40):
        now = _scroll(page, "#viewer") + _scroll(page, "#thumbnails")
        if now == last:
            return
        last = now
        page.wait_for_timeout(300)


def test_a_long_press_then_a_slide_moves_a_page_a_short_slide_scrolls_the_column(finger_page, ui):
    page = finger_page
    open_doc(page, ui, _long_pdf(), "long.pdf", PAGES)
    nav = "#thumbnails"
    page.wait_for_function("(s) => { const n = document.querySelector(s); return n.scrollHeight > n.clientHeight + 200; }", arg=nav)
    first = page.locator('.thumb[data-page="0"]')
    third = page.locator('.thumb[data-page="2"]').bounding_box()
    # a short slide upwards: the column scrolls, no page moves
    a = centre(page.locator('.thumb[data-page="1"]').bounding_box())
    slide(page, a, (a[0], a[1] - 150))
    page.wait_for_timeout(300)
    assert _scroll(page, nav)[1] > 40, _scroll(page, nav)
    assert _order() == [f"Feuille{i + 1}" for i in range(PAGES)]
    _settle(page)
    page.evaluate("(s) => { document.querySelector(s).scrollTop = 0; }", nav)
    page.wait_for_timeout(100)
    # a long press on the first, then a slide below the third: the first page goes after it
    a = centre(first.bounding_box())
    slide(page, a, (a[0], third["y"] + third["height"] * 0.9), hold_ms=700)
    page.wait_for_function("() => Editor.state.doc && Editor.state.doc.undo_label", timeout=5000)
    page.wait_for_timeout(300)
    assert _order()[:3] == ["Feuille2", "Feuille3", "Feuille1"], _order()


def test_under_main_a_slide_scrolls_both_ways(finger_page, ui):
    page = finger_page
    ui.open_bytes(page, "doc.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "doc.pdf", 3)
    for _ in range(4):
        page.locator("#btn-zoom-in").click()
    page.wait_for_function("(() => { const v = document.getElementById('viewer');"
                           " return v.scrollWidth > v.clientWidth + 100 && v.scrollHeight > v.clientHeight + 300; })()")
    page.evaluate("(() => { const v = document.getElementById('viewer'); v.scrollLeft = 100; v.scrollTop = 200; })()")
    revision = page.evaluate("Editor.state.doc.revision")
    page.locator("#btn-main").click()
    expect(page.locator("#btn-main")).to_have_attribute("aria-pressed", "true")
    left, top = _scroll(page, "#viewer")
    a = centre(page.locator("#viewer").bounding_box())
    slide(page, a, (a[0] - 80, a[1] - 150))
    after = _scroll(page, "#viewer")
    assert abs(after[0] - (left + 80)) <= 3 and abs(after[1] - (top + 150)) <= 3, (left, top, after)
    slide(page, a, (a[0] + 60, a[1] + 100))
    back = _scroll(page, "#viewer")
    assert abs(back[0] - (after[0] - 60)) <= 3 and abs(back[1] - (after[1] - 100)) <= 3, (after, back)
    assert page.evaluate("String(window.getSelection())") == ""
    assert page.evaluate("Editor.state.doc.revision") == revision


def test_at_rest_a_slide_off_the_words_scrolls_the_page_and_a_tap_still_works(finger_page, ui):
    page = finger_page
    open_doc(page, ui, _long_pdf(), "long.pdf", PAGES)
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")
    page.wait_for_function("(() => { const v = document.getElementById('viewer'); return v.scrollHeight > v.clientHeight + 300; })()")
    # a tap on a thumbnail shows its page, as before the step (first: in Chromium driven by the
    # debugging port, a tap after a slide of the page gives no click, with or without the step)
    tap(page, *centre(page.locator('.thumb[data-page="3"]').bounding_box()))
    page.wait_for_function("Editor.state.page === 3")
    page.evaluate("document.getElementById('viewer').scrollTop = 0")
    _settle(page)
    revision = page.evaluate("Editor.state.doc.revision")
    img = page.locator(".page-slot[data-page='0']").bounding_box()
    a = (img["x"] + img["width"] * 0.6, img["y"] + img["height"] * 0.6)  # blank: under the words
    top = _scroll(page, "#viewer")[1]
    slide(page, a, (a[0], a[1] - 200))
    page.wait_for_timeout(300)
    assert _scroll(page, "#viewer")[1] > top + 60, (top, _scroll(page, "#viewer"))
    assert page.evaluate("String(window.getSelection())") == ""
    assert page.evaluate("Editor.state.doc.revision") == revision
