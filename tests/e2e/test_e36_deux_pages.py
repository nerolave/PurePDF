"""Step 36, recette points 1 to 6: two pages side by side, and the pages that flow in rows.

The page is driven as a user does, in a wide browser window (1 920 x 1 080), the panel open then
closed: the button « Deux pages côte à côte » of the zoom pill, « Zoom avant », « Zoom arrière »,
« Ajuster à la largeur », « Réinitialiser le zoom », the button of the panel, a window resized,
a scroll of the page area, a click on a page and on a thumbnail, Pg Suiv and Pg Préc. Each
effect is read on the screen (the places of the pages, .page-slot, by getBoundingClientRect) and
in Editor.state. The PDF are made here: nine A4 pages, and pages of sizes and orientations that
differ.

This file is the frozen negative control of the step: without the step, the button does not
exist and the pages stay one per row at every zoom.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect
from volet_droit import toggle_panel

TWO = "Deux pages côte à côte"
WIDE = {"width": 1920, "height": 1080}
ORDINARY = {"width": 1280, "height": 900}
ZOOM_STEPS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4, 6, 8]
GAP = 16   # --page-gap of app.css
# (width, height) of each page of the mixed document, in points
MIXED = [(595, 842), (842, 595), (420, 595), (612, 792), (595, 842), (300, 420), (842, 595)]


# ---- documents ----------------------------------------------------------------------------

def a4_pdf(count: int = 9) -> bytes:
    doc = pymupdf.open()
    for n in range(count):
        p = doc.new_page(width=595, height=842)
        p.insert_text((60, 80), f"Page {n + 1}", fontsize=36)
        p.insert_text((60, 782), f"Bas de la page {n + 1}", fontsize=20)
    data = doc.tobytes()
    doc.close()
    return data


def mixed_pdf() -> bytes:
    doc = pymupdf.open()
    for n, (w, h) in enumerate(MIXED):
        p = doc.new_page(width=w, height=h)
        p.insert_text((40, 60), f"Page {n + 1}", fontsize=28)
    data = doc.tobytes()
    doc.close()
    return data


# ---- helpers, shared with test_e36_outils.py ------------------------------------------------

def open_doc(page, ui, data: bytes, name: str, pages: int, viewport=WIDE) -> None:
    page.set_viewport_size(viewport)
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    expect(page.locator("#page-image")).to_be_visible()
    page.wait_for_function("document.getElementById('page-image').complete")


def two_button(page):
    return page.locator("#zoom-pill").get_by_role("button", name=TWO, exact=True)


def set_panel(page, open_: bool) -> None:
    want = "ouvert" if open_ else "ferme"
    if page.locator("#app-frame").get_attribute("data-volet") != want:
        toggle_panel(page)
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", want)
    settle(page)


def settle(page) -> None:
    """Two animation frames and the settle time of the scroll (SETTLE_MS of core.js, 150 ms)."""
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")
    page.wait_for_timeout(250)


_LAYOUT = """() => {
  const v = document.getElementById('viewer');
  const vr = v.getBoundingClientRect();
  const c = document.getElementById('page-column').getBoundingClientRect();
  const st = getComputedStyle(v);
  return {
    scrollTop: v.scrollTop, scrollLeft: v.scrollLeft, clientWidth: v.clientWidth, clientHeight: v.clientHeight,
    scrollWidth: v.scrollWidth, top: vr.top + v.clientTop, left: vr.left + v.clientLeft,
    padTop: parseFloat(st.paddingTop), padLeft: parseFloat(st.paddingLeft), padRight: parseFloat(st.paddingRight),
    column: {x: c.left, w: c.width},
    slots: [...document.querySelectorAll('#page-column > .page-slot')].map((s) => {
      const r = s.getBoundingClientRect();
      return {page: Number(s.dataset.page), x: r.left, y: r.top, w: r.width, h: r.height,
              offsetParent: s.querySelector(':scope > img') && s.querySelector(':scope > img').offsetParent
                ? s.querySelector(':scope > img').offsetParent.id : null};
    }),
  };
}"""


def layout(page) -> dict:
    return page.evaluate(_LAYOUT)


def rows_of(slots: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for s in slots:
        if rows and abs(rows[-1][0]["y"] - s["y"]) <= 0.5:
            rows[-1].append(s)
        else:
            rows.append([s])
    return rows


def row_width(row: list[dict]) -> float:
    return sum(s["w"] for s in row) + GAP * (len(row) - 1)


def check_rows(page) -> list[list[dict]]:
    """The places flow in rows at every zoom, 100 % included (decision of the human of 2026-11-27,
    « Deux si la place »): in the order of the document, aligned at their top, GAP apart in a row
    as between two rows, as many in a row as the width of the column holds (at least one)."""
    lay = layout(page)
    slots = lay["slots"]
    assert [s["page"] for s in slots] == list(range(len(slots)))
    rows = rows_of(slots)
    width = lay["column"]["w"]
    for k, row in enumerate(rows):
        for a, b in zip(row, row[1:]):
            assert abs(b["x"] - (a["x"] + a["w"]) - GAP) <= 1, (k, a, b)
        if len(row) > 1:
            assert row_width(row) <= width + 1, (k, row_width(row), width)
        if k + 1 < len(rows):
            nxt = rows[k + 1]
            assert row_width(row) + GAP + nxt[0]["w"] > width - 1, (k, row_width(row), nxt[0]["w"], width)
            bottom = max(s["y"] + s["h"] for s in row)
            assert abs(nxt[0]["y"] - bottom - GAP) <= 1, (k, bottom, nxt[0]["y"])
    # #page-image keeps #viewer as its offsetParent: the layers of the modules stay on their page
    assert all(s["offsetParent"] in (None, "viewer") for s in slots), slots
    return rows


def slot_box(page, n: int) -> dict:
    return page.locator(f'#page-column > .page-slot[data-page="{n}"]').bounding_box()


def in_view(page, n: int) -> bool:
    lay = layout(page)
    s = next(s for s in lay["slots"] if s["page"] == n)
    shown_h = min(s["y"] + s["h"], lay["top"] + lay["clientHeight"]) - max(s["y"], lay["top"])
    shown_w = min(s["x"] + s["w"], lay["left"] + lay["clientWidth"]) - max(s["x"], lay["left"])
    return shown_h > 40 and shown_w > 40


def zoom(page) -> float:
    return page.evaluate("Editor.state.zoom")


def current(page) -> int:
    return page.evaluate("Editor.state.page")


def go_thumb(page, n: int) -> None:
    """A click on the thumbnail of page n (0 based)."""
    page.locator(f'.thumb[data-page="{n}"]').click()
    page.wait_for_function("(n) => Editor.state.page === n", arg=n)
    settle(page)


def side_by_side(page, a: int, b: int) -> bool:
    lay = layout(page)
    sa = next(s for s in lay["slots"] if s["page"] == a)
    sb = next(s for s in lay["slots"] if s["page"] == b)
    return abs(sa["y"] - sb["y"]) <= 0.5 and sb["x"] > sa["x"]


def two_pages(page) -> None:
    two_button(page).click()
    settle(page)


# ---- point 1: the button -----------------------------------------------------------------

def test_the_button_is_an_icon_with_its_name_disabled_without_document_and_for_one_page(page, ui):
    page.set_viewport_size(WIDE)
    button = two_button(page)
    expect(button).to_be_visible()
    expect(button).to_be_disabled()
    expect(button).to_have_attribute("title", TWO)
    expect(button).to_have_attribute("aria-label", TWO)
    assert button.inner_text().strip() == ""
    assert button.locator("svg use").get_attribute("href") == "#i-twopages"
    open_doc(page, ui, a4_pdf(1), "une.pdf", 1)
    expect(button).to_be_disabled()
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    expect(button).to_be_enabled()
    # the pill keeps every button apart, the new one included
    boxes = page.evaluate("""() => [...document.querySelectorAll('#zoom-pill > *')]
        .filter(e => e.offsetParent !== null).map(e => { const r = e.getBoundingClientRect();
          return [e.id || e.className, r.left, r.top, r.right, r.bottom]; })""")
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[3] <= b[1] + 0.5 or b[3] <= a[1] + 0.5 or a[4] <= b[2] + 0.5 or b[4] <= a[2] + 0.5, (a, b)


@pytest.mark.parametrize("panel_open", [True, False])
def test_the_button_puts_the_page_and_its_neighbour_side_by_side_in_the_width(page, ui, panel_open):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    set_panel(page, panel_open)
    go_thumb(page, 4)
    check_rows(page)
    two_pages(page)
    z = zoom(page)
    assert z > 1 and all(abs(z - s) > 1e-3 for s in ZOOM_STEPS), z
    # the button sets the zoom, nothing more: a second click gives the same zoom
    two_pages(page)
    assert abs(zoom(page) - z) < 1e-6
    assert current(page) == 4
    assert side_by_side(page, 4, 5)
    lay = layout(page)
    width = lay["column"]["w"]
    pair = [s for s in lay["slots"] if s["page"] in (4, 5)]
    assert width - 12 <= row_width(pair) <= width, (row_width(pair), width)
    assert in_view(page, 4)
    expect(page.locator("#zoom-page")).to_have_text("5")
    check_rows(page)
    # the zoom of the button is no step: the zoom buttons go on from the step next to it
    page.get_by_role("button", name="Zoom avant").click()
    settle(page)
    assert zoom(page) == min(s for s in ZOOM_STEPS if s > z + 1e-6)
    assert in_view(page, 4)
    check_rows(page)
    two_pages(page)
    assert abs(zoom(page) - z) < 1e-6
    page.get_by_role("button", name="Zoom arrière").click()
    settle(page)
    assert zoom(page) == max(s for s in ZOOM_STEPS if s < z - 1e-6)
    assert in_view(page, 4)
    check_rows(page)


def test_the_last_page_of_an_odd_document_ends_alone_in_its_row(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    go_thumb(page, 8)
    two_pages(page)
    rows = check_rows(page)
    assert [[s["page"] for s in r] for r in rows] == [[0, 1], [2, 3], [4, 5], [6, 7], [8]]
    assert current(page) == 8
    assert in_view(page, 8)


# ---- point 2: the panel and the window do not change the zoom --------------------------------

def test_the_panel_and_the_window_keep_the_zoom_and_the_page_shown(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    go_thumb(page, 4)
    two_pages(page)
    z = zoom(page)
    top = slot_box(page, 4)["y"]
    for gesture in ("close", "open", "narrow", "wide"):
        if gesture in ("close", "open"):
            set_panel(page, gesture == "open")
        else:
            page.set_viewport_size(ORDINARY if gesture == "narrow" else WIDE)
            settle(page)
        assert zoom(page) == z, gesture
        assert current(page) == 4, gesture
        assert in_view(page, 4), gesture
        # the page shown keeps its place in the height of the view
        assert abs(slot_box(page, 4)["y"] - top) <= 2, (gesture, slot_box(page, 4)["y"], top)
        check_rows(page)
    assert side_by_side(page, 4, 5)


# ---- point 3: back to 100 % ---------------------------------------------------------------

@pytest.mark.parametrize("way", ["button", "Control+0"])
def test_reset_gives_100_one_page_per_row_where_two_do_not_fit_and_two_a4_on_a_wide_screen(page, ui, way):
    # an ordinary window, the panel open: the page area is narrower than two A4 pages at 100 %
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9, viewport=ORDINARY)
    go_thumb(page, 2)
    two_pages(page)
    assert side_by_side(page, 2, 3)
    if way == "button":
        page.locator("#zoom-pill").get_by_role("button", name="Réinitialiser le zoom (100 %)", exact=True).click()
    else:
        page.evaluate("document.activeElement && document.activeElement.blur()")
        page.keyboard.press("Control+0")
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    settle(page)
    assert current(page) == 2
    assert in_view(page, 2)
    assert all(len(row) == 1 for row in check_rows(page))
    # 1 920 x 1 080 at 100 %: two A4 pages side by side (« Deux si la place »)
    page.set_viewport_size(WIDE)
    settle(page)
    assert zoom(page) == 1
    assert current(page) == 2 and in_view(page, 2)
    rows = check_rows(page)
    assert all(len(r) == 2 for r in rows[:-1]) and side_by_side(page, 2, 3), [len(r) for r in rows]


# ---- point 4: rows ------------------------------------------------------------------------

@pytest.mark.parametrize("panel_open", [True, False])
def test_pages_of_any_size_flow_in_rows_in_order_aligned_at_their_top(page, ui, panel_open):
    open_doc(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    set_panel(page, panel_open)
    for label in ("100 %", "75 %", "50 %", "25 %"):
        while page.locator("#zoom-factor").inner_text() != label:
            page.get_by_role("button", name="Zoom arrière").click()
        settle(page)
        z = zoom(page)
        rows = check_rows(page)
        for s, (w, h) in zip(layout(page)["slots"], MIXED):
            assert abs(s["w"] - w * z) <= 1 and abs(s["h"] - h * z) <= 1, (s, w, h, z)
        if label == "25 %":
            assert len(rows[0]) >= 3, rows
    # the rows are made again when the panel changes, the page shown kept
    go_thumb(page, 3)
    set_panel(page, not panel_open)
    check_rows(page)
    assert current(page) == 3 and in_view(page, 3)


def test_two_pages_of_other_sizes_side_by_side_are_aligned_at_their_top(page, ui):
    open_doc(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    go_thumb(page, 1)
    two_pages(page)
    assert side_by_side(page, 0, 1)
    a, b = slot_box(page, 0), slot_box(page, 1)
    assert abs(a["y"] - b["y"]) <= 0.5 and a["height"] > b["height"]
    check_rows(page)


# ---- point 5: Ajuster à la largeur --------------------------------------------------------------

def test_fit_width_gives_one_page_the_width_and_a_strong_zoom_keeps_its_left_edge(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    go_thumb(page, 4)
    two_pages(page)
    page.get_by_role("button", name="Ajuster à la largeur").click()
    settle(page)
    lay = layout(page)
    row = next(r for r in check_rows(page) if any(s["page"] == 4 for s in r))
    assert len(row) == 1
    assert abs(row[0]["w"] - (lay["column"]["w"] - 2)) <= 2, (row[0]["w"], lay["column"]["w"])
    assert lay["scrollWidth"] <= lay["clientWidth"], lay
    assert current(page) == 4 and in_view(page, 4)
    # a page wider than the area: the horizontal bar reaches its left edge
    while page.locator("#zoom-factor").inner_text() != "300 %":
        page.get_by_role("button", name="Zoom avant").click()
    settle(page)
    page.evaluate("document.getElementById('viewer').scrollLeft = 0")
    lay = layout(page)
    s = next(s for s in lay["slots"] if s["page"] == 4)
    assert lay["scrollWidth"] > lay["clientWidth"]
    assert s["x"] >= lay["left"] + lay["padLeft"] - 1, (s["x"], lay["left"], lay["padLeft"])
    page.evaluate("document.getElementById('viewer').scrollLeft = 1e9")
    lay = layout(page)
    s = next(s for s in lay["slots"] if s["page"] == 4)
    assert s["x"] + s["w"] <= lay["left"] + lay["clientWidth"] + 1, (s, lay["clientWidth"])


# ---- point 6: scrolling by rows ----------------------------------------------------------------

def test_scroll_click_thumbnails_and_page_keys_go_by_rows(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    two_pages(page)
    assert side_by_side(page, 0, 1) and side_by_side(page, 4, 5)
    lay = layout(page)
    # a scroll that shows the row of pages 5 and 6 the most: page 5, its first page, is current
    third = next(s for s in lay["slots"] if s["page"] == 4)
    page.evaluate("(d) => { document.getElementById('viewer').scrollTop += d; }", third["y"] - lay["top"] - 10)
    page.wait_for_function("Editor.state.page === 4")
    expect(page.locator("#zoom-page")).to_have_text("5")
    # a click on the page on the right makes it current; « Page N » keeps the first of its row
    right = slot_box(page, 5)
    page.mouse.click(right["x"] + right["width"] * 0.8, right["y"] + right["height"] * 0.3)
    page.wait_for_function("Editor.state.page === 5")
    expect(page.locator("#zoom-page")).to_have_text("5")
    # a small scroll in the same row keeps the page clicked current
    page.evaluate("document.getElementById('viewer').scrollTop += 40")
    settle(page)
    assert current(page) == 5
    # a thumbnail brings its row at the top of the view
    go_thumb(page, 7)
    lay = layout(page)
    row = [s for s in lay["slots"] if s["page"] in (6, 7)]
    assert all(abs(s["y"] - (lay["top"] + lay["padTop"])) <= 2 for s in row), (row, lay["top"])
    expect(page.locator("#zoom-page")).to_have_text("7")
    # Pg Suiv and Pg Préc on the page area go by a row
    page.locator("#viewer").click(position={"x": 5, "y": 5})   # the focus on the page area
    page.keyboard.press("PageDown")
    page.wait_for_function("Editor.state.page === 8")
    settle(page)
    assert abs(slot_box(page, 8)["y"] - (layout(page)["top"] + layout(page)["padTop"])) <= 2
    expect(page.locator("#zoom-page")).to_have_text("9")
    page.keyboard.press("PageUp")
    page.wait_for_function("Editor.state.page === 6")
    settle(page)
    assert abs(slot_box(page, 6)["y"] - (layout(page)["top"] + layout(page)["padTop"])) <= 2
    page.keyboard.press("PageUp")
    page.wait_for_function("Editor.state.page === 4")
    expect(page.locator("#zoom-page")).to_have_text("5")
    # every change of zoom keeps the page shown on the screen
    for name in ("Zoom avant", "Zoom arrière", "Zoom arrière", "Ajuster à la largeur"):
        page.get_by_role("button", name=name).click()
        settle(page)
        assert current(page) == 4 and in_view(page, 4), name
        check_rows(page)


def test_page_keys_go_by_one_page_when_a_row_holds_one_page(page, ui):
    open_doc(page, ui, a4_pdf(5), "cinq.pdf", 5, viewport=ORDINARY)
    assert all(len(r) == 1 for r in check_rows(page))
    page.locator("#viewer").click(position={"x": 5, "y": 5})   # the focus on the page area
    page.keyboard.press("PageDown")
    page.wait_for_function("Editor.state.page === 1")
    page.keyboard.press("PageDown")
    page.wait_for_function("Editor.state.page === 2")
    page.keyboard.press("PageUp")
    page.wait_for_function("Editor.state.page === 1")


# ---- the images of the pages shown at a small zoom (test_e12_defilement, bound agreed 2026-11-27) ----

_SOURCES = """() => {
  const v = document.getElementById('viewer');
  const top = v.scrollTop, h = v.clientHeight;
  const withSrc = [...document.querySelectorAll('#viewer #page-image, #viewer img.page-read')]
    .filter((i) => i.getAttribute('src'));
  const visible = [...document.querySelectorAll('#viewer .page-slot')].filter((s) =>
    s.offsetTop < top + h && s.offsetTop + s.offsetHeight > top);
  const missing = visible.filter((s) => {
    const i = s.querySelector(':scope > #page-image, :scope > img.page-read');
    return !i || !i.getAttribute('src');
  }).map((s) => Number(s.dataset.page));
  const far = withSrc.map((i) => i.parentNode).filter((s) =>
    s.offsetTop + s.offsetHeight < top - 2 * h - 1 || s.offsetTop > top + 3 * h + 1)
    .map((s) => Number(s.dataset.page)).filter((n) => n !== Editor.state.page);
  return {count: withSrc.length, visible: visible.length, missing, far,
          current: visible.some((s) => Number(s.dataset.page) === Editor.state.page)};
}"""


def test_at_a_small_zoom_every_page_shown_has_its_image_and_no_more(page, ui):
    open_doc(page, ui, a4_pdf(300), "long.pdf", 300, viewport=ORDINARY)
    go_thumb(page, 80)
    while page.locator("#zoom-factor").inner_text() != "25 %":
        page.get_by_role("button", name="Zoom arrière").click()
    settle(page)
    s = page.evaluate(_SOURCES)
    assert s["visible"] >= 20 and s["current"], s          # more pages shown than sixteen
    assert not s["missing"], s                              # each with its image
    assert s["count"] == s["visible"], s                    # and not one image more
    assert not s["far"], s
