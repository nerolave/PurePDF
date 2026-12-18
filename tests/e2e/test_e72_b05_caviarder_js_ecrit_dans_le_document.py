"""Step 72, defect B05: a zone to mask dragged by a finger, then given up by a second finger, was written.

Round 4: when a second finger lands, the finger bridge (main.js, ``giveUp``) gives up the gesture of
the first finger: a mousemove back to the press, then a mouseup marked ``noTap``, with no click.
caviarder.js read that mouseup as the end of a drag: ``dropMark`` sent
``/api/structure/marks/change`` with the rectangle of before and said « Zone à masquer déplacée. »
(or « redimensionnée ») though nothing had moved.

Expected (recipe .claude/conv/editeur-pdf/recettes/72.md, point 3: a second finger stops the gesture
of the first, which lays, moves and selects nothing): no call changing the marks, no message, the
mark keeps its rectangle and is shown where it was, the zoom changed. A zone traced by the finger
under « Zone à masquer » then given up is never laid. The fingers are Chromium's, as in
``test_e72_pincer``.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e51_pdfs
from test_e51_zone_a_masquer import draw_over, open_doc, redacts, screen_point, start_tool, wait_marks, word_rect
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e72_deuxieme_doigt import one_then_two
from test_e72_pincer import zoom


def _shown(page) -> list[float]:
    """The mark shown, in fractions of its page, which the zoom does not change."""
    return page.evaluate("""() => {
        const m = document.querySelector('.cav-mark').getBoundingClientRect();
        const p = document.querySelector(".page-slot[data-page='0']").getBoundingClientRect();
        return [(m.left - p.left) / p.width, (m.top - p.top) / p.height, m.width / p.width, m.height / p.height];
    }""")


def _watch_writes(page) -> list[str]:
    seen: list[str] = []
    page.on("request", lambda r: seen.append(r.url) if "/api/structure/marks/" in r.url else None)
    return seen


@pytest.mark.parametrize("kind", ["move", "resize"])
def test_a_mark_dragged_by_a_finger_then_given_up_by_a_second_finger_is_not_written(finger_page, ui, kind):
    page = finger_page
    open_doc(page, ui, "texte.pdf", e51_pdfs.text_page())
    start_tool(page)
    draw_over(page, 0, word_rect(0, e51_pdfs.SECRET))
    wait_marks(page, 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    mark = page.locator(".cav-mark")
    # chosen first, as in test_e71_cadres_au_doigt: its handles are shown, and the press of the
    # finger draws the layer again under it no more (that redraw lets the browser scroll the finger)
    mark.click()
    expect(page.locator(".cav-handle[data-h='se']")).to_be_visible()
    if kind == "resize":
        hb = page.locator(".cav-handle[data-h='se']").bounding_box()
        a = (hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2)
    else:
        box = mark.bounding_box()
        a = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(600)   # the message of the laying is out of the way of the count below
    before_doc = redacts()
    before_shown = _shown(page)
    zoom0 = zoom(page)
    writes = _watch_writes(page)
    down = screen_point(page, 0, 0, 40)[1] - screen_point(page, 0, 0, 0)[1]
    one_then_two(page, a, (a[0] + down, a[1] + down))
    assert zoom(page) > zoom0 * 1.5, (zoom0, zoom(page))
    page.wait_for_timeout(500)
    assert writes == [], writes
    for said in ("déplacée", "redimensionnée"):
        expect(page.locator("#messages .message", has_text=said)).to_have_count(0)
    assert redacts() == before_doc, (before_doc, redacts())
    wait_marks(page, 1)
    after_shown = _shown(page)
    assert all(abs(x - y) < 0.005 for x, y in zip(before_shown, after_shown)), (before_shown, after_shown)


def test_a_zone_traced_by_a_finger_then_given_up_by_a_second_finger_is_not_laid(finger_page, ui):
    page = finger_page
    open_doc(page, ui, "texte.pdf", e51_pdfs.text_page())
    start_tool(page)
    rect = word_rect(0, e51_pdfs.SECRET)
    page.locator(".page-slot[data-page='0']").scroll_into_view_if_needed()
    a = screen_point(page, 0, rect.x0 - 3, rect.y0 - 3)
    b = screen_point(page, 0, rect.x1 + 3, rect.y1 + 3)
    writes = _watch_writes(page)
    one_then_two(page, a, b)
    assert zoom(page) > 1.5, zoom(page)
    page.wait_for_timeout(500)
    assert writes == [], writes
    expect(page.locator("#messages .message", has_text="Zone à masquer posée")).to_have_count(0)
    expect(page.locator(".cav-rubber")).to_have_count(0)
    wait_marks(page, 0)
    assert redacts() == [[]], redacts()
