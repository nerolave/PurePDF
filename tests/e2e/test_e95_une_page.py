"""Step 95: « Une page » beside « Deux pages côte à côte », the number of the pages shown, and the
bar of the zoom that stays in the page area of a narrow window.

Driven as a user does; each effect is read on the screen (the places of the pages, the text of the
counter, the mark of the buttons). The defect of the human (2026-12-22): two pages shown, the
counter named the left one alone (1, 3, 5...), whatever the page looked at, and no button came back
to one page.
"""

from __future__ import annotations

import pymupdf
import pytest
import test_e36_deux_pages as d
from playwright.sync_api import expect
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e72_pincer import pinch, viewer_centre

ONE = "Une page"


def button(page, name: str):
    return page.locator("#zoom-pill").get_by_role("button", name=name, exact=True)


def press(page, name: str) -> None:
    button(page, name).click()
    d.settle(page)


def marks(page) -> tuple[str, str]:
    return tuple(button(page, n).get_attribute("aria-pressed") for n in (ONE, d.TWO))


def counter(page) -> str:
    return page.locator("#zoom-where").inner_text().replace("\n", "")


def whole(page, n: int) -> bool:
    """The page is wholly between the top of the area and the top of the bar of the zoom."""
    lay, box = d.layout(page), d.slot_box(page, n)
    bar = page.locator("#zoom-pill").bounding_box()
    return box["y"] >= lay["top"] - 1 and box["y"] + box["height"] <= bar["y"] + 1


# ---- the number of the pages ----------------------------------------------------------------

def test_the_counter_names_the_two_pages_shown_then_the_one(page, ui):
    d.open_doc(page, ui, d.a4_pdf(12), "douze.pdf", 12)
    d.go_thumb(page, 3)
    d.two_pages(page)
    assert counter(page) == "Pages 3 et 4 / 12"
    press(page, ONE)
    assert counter(page) == "Page 4 / 12"
    d.two_pages(page)
    assert counter(page) == "Pages 3 et 4 / 12"
    press(page, "Ajuster à la largeur")
    assert counter(page) == "Page 4 / 12"


def test_the_counter_follows_the_scroll_and_the_page_keys_in_both_displays(page, ui):
    d.open_doc(page, ui, d.a4_pdf(5), "cinq.pdf", 5)
    d.two_pages(page)
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    seen = [counter(page)]
    for key in ("PageDown", "PageDown", "PageUp"):
        page.keyboard.press(key)
        d.settle(page)
        seen.append(counter(page))
    assert seen == ["Pages 1 et 2 / 5", "Pages 3 et 4 / 5", "Page 5 / 5", "Pages 3 et 4 / 5"]
    press(page, ONE)
    seen = []
    for key in ("PageDown", "PageDown", "PageUp"):
        page.keyboard.press(key)
        d.settle(page)
        seen.append(counter(page))
    assert seen == ["Page 4 / 5", "Page 5 / 5", "Page 4 / 5"]
    step = d.slot_box(page, 1)["y"] - d.slot_box(page, 0)["y"]
    box = d.slot_box(page, 3)
    page.mouse.move(box["x"] + 50, box["y"] + 200)
    page.mouse.wheel(0, -2 * step)
    page.wait_for_function("Editor.state.page === 1")
    assert counter(page) == "Page 2 / 5"


def test_more_than_two_pages_in_a_row_are_named_first_to_last_and_mark_no_button(page, ui):
    d.open_doc(page, ui, d.a4_pdf(12), "douze.pdf", 12)
    while page.locator("#zoom-factor").inner_text() != "25 %":
        page.get_by_role("button", name="Zoom arrière").click()
    d.settle(page)
    row = len(d.check_rows(page)[0])
    assert row > 2
    assert counter(page) == f"Pages 1 à {row} / 12"
    assert marks(page) == ("false", "false")


def test_the_field_of_the_counter_opens_and_closes_with_two_pages_shown(page, ui):
    d.open_doc(page, ui, d.a4_pdf(12), "douze.pdf", 12)
    d.two_pages(page)
    page.locator("#zoom-where").click()
    field = page.locator("#zoom-goto")
    expect(field).to_have_value("1")
    expect(page.locator("#zoom-last")).to_be_hidden()
    field.fill("6")
    field.press("Enter")
    d.settle(page)
    assert counter(page) == "Pages 5 et 6 / 12"


# ---- « Une page » -----------------------------------------------------------------------------

def test_one_page_shows_the_page_looked_at_whole_and_alone_in_its_row(page, ui):
    d.open_doc(page, ui, d.a4_pdf(9), "neuf.pdf", 9)
    d.go_thumb(page, 5)
    d.two_pages(page)
    assert marks(page) == ("false", "true")
    press(page, ONE)
    assert marks(page) == ("true", "false")
    assert d.current(page) == 5
    assert whole(page, 5)
    rows = d.rows_of(d.layout(page)["slots"])
    assert [len(r) for r in rows] == [1] * 9
    # the width would hold two pages at this zoom: the display holds one, whatever the window
    assert 2 * rows[0][0]["w"] + d.GAP < d.layout(page)["column"]["w"]
    d.set_panel(page, False)
    assert [len(r) for r in d.rows_of(d.layout(page)["slots"])] == [1] * 9
    assert marks(page) == ("true", "false") and d.current(page) == 5
    # a zoom by hand gives the rows back
    press(page, "Zoom arrière")
    assert len(d.check_rows(page)[0]) == 2
    assert marks(page) == ("false", "true") and d.current(page) == 5


def test_the_marks_follow_the_width_of_the_window(page, ui):
    d.open_doc(page, ui, d.a4_pdf(9), "neuf.pdf", 9)
    assert marks(page) == ("false", "true")   # 1 920 points wide at 100 %
    page.set_viewport_size(d.ORDINARY)
    d.settle(page)
    assert marks(page) == ("true", "false")
    # the last page of an odd document, alone in its row, is still the display of two pages
    page.set_viewport_size(d.WIDE)
    d.go_thumb(page, 8)
    assert marks(page) == ("false", "true")
    assert counter(page) == "Page 9 / 9"


def test_the_buttons_without_a_document_and_for_one_page(page, ui):
    expect(button(page, ONE)).to_be_disabled()
    assert marks(page) == ("false", "false")
    d.open_doc(page, ui, d.a4_pdf(1), "une.pdf", 1)
    expect(button(page, ONE)).to_be_enabled()
    expect(button(page, d.TWO)).to_be_disabled()
    assert marks(page) == ("true", "false")
    press(page, ONE)
    assert whole(page, 0)


def test_a_wide_page_among_others_is_shown_whole(page, ui):
    d.open_doc(page, ui, d.mixed_pdf(), "melange.pdf", len(d.MIXED), viewport=d.ORDINARY)
    d.go_thumb(page, 1)
    press(page, ONE)
    assert whole(page, 1)
    lay = d.layout(page)
    assert lay["scrollWidth"] <= lay["clientWidth"]
    assert [len(r) for r in d.rows_of(lay["slots"])] == [1] * len(d.MIXED)


def test_the_presentation_gives_one_page_back(page, ui):
    d.open_doc(page, ui, d.a4_pdf(9), "neuf.pdf", 9)
    d.go_thumb(page, 3)
    press(page, ONE)
    zoom = d.zoom(page)
    page.keyboard.press("F5")
    page.wait_for_function("document.documentElement.classList.contains('e81-on')")
    page.keyboard.press("Escape")
    page.wait_for_function("!document.documentElement.classList.contains('e81-on')")
    d.settle(page)
    assert abs(d.zoom(page) - zoom) < 1e-6
    assert marks(page) == ("true", "false")
    assert counter(page) == "Page 4 / 9"


def test_a_link_that_sets_its_zoom_keeps_one_page_per_row(page, ui):
    doc = pymupdf.open(stream=d.a4_pdf(9))
    doc[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(60, 200, 360, 260), "page": 4,
                        "to": pymupdf.Point(0, 0), "zoom": 0.75})
    d.open_doc(page, ui, doc.tobytes(), "lien.pdf", 9)
    press(page, ONE)
    page.locator(".e38-zone").first.wait_for(state="attached")
    box = page.locator(".e38-zone").first.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_function("Editor.state.page === 4 && Math.abs(Editor.state.zoom - 0.75) < 1e-3")
    d.settle(page)
    assert marks(page) == ("true", "false")
    assert counter(page) == "Page 5 / 9"


def test_a_finger_gives_one_page_and_a_pinch_gives_the_rows_back(finger_page, ui):  # noqa: F811
    page = finger_page
    d.open_doc(page, ui, d.a4_pdf(9), "neuf.pdf", 9)
    d.go_thumb(page, 3)
    button(page, ONE).tap()
    d.settle(page)
    assert marks(page) == ("true", "false") and counter(page) == "Page 4 / 9"
    pinch(page, viewer_centre(page), 260, 230)
    d.settle(page)
    assert len(d.check_rows(page)[0]) == 2
    assert marks(page) == ("false", "true")


# ---- the bar ------------------------------------------------------------------------------------

def test_the_two_buttons_are_neighbours_and_stay_under_the_pointer(page, ui):
    d.open_doc(page, ui, d.a4_pdf(12), "douze.pdf", 12)
    one, two = button(page, ONE), button(page, d.TWO)
    assert one.evaluate("(b) => b.nextElementSibling.id") == "btn-two-pages"
    d.two_pages(page)
    was = one.bounding_box()["x"], two.bounding_box()["x"]
    press(page, ONE)
    assert (one.bounding_box()["x"], two.bounding_box()["x"]) == was


@pytest.mark.parametrize("count", [12, 1200])
@pytest.mark.parametrize("panel_open", [True, False])
@pytest.mark.parametrize("width", [1280, 1024, 960, 800, 640])
def test_the_bar_stays_in_the_page_area_and_below_the_last_page(page, ui, width, panel_open, count):
    d.open_doc(page, ui, d.a4_pdf(count), "etroit.pdf", count, viewport={"width": width, "height": 700})
    d.set_panel(page, panel_open)
    stage, bar = page.locator("#stage").bounding_box(), page.locator("#zoom-pill").bounding_box()
    assert bar["x"] >= stage["x"] and bar["x"] + bar["width"] <= stage["x"] + stage["width"], (bar, stage)
    outside = page.evaluate("""() => { const p = document.getElementById('zoom-pill').getBoundingClientRect();
      return [...document.querySelectorAll('#zoom-pill button, #zoom-where, #zoom-factor')].filter((b) => {
        const r = b.getBoundingClientRect();
        const x = r.left + r.width / 2, y = r.top + r.height / 2, at = document.elementFromPoint(x, y);
        return r.width && (r.left < p.left || r.right > p.right || r.top < p.top || r.bottom > p.bottom ||
          !(at && (b.contains(at) || at.contains(b)))); }).map((b) => b.id || b.title); }""")
    assert not outside
    # scrolled to its end, the document shows the foot of its last page above the bar
    page.evaluate("document.getElementById('viewer').scrollTop = 1e9")
    d.settle(page)
    last = d.slot_box(page, count - 1)
    assert last["y"] + last["height"] <= bar["y"] + 1, (last, bar)
