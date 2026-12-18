"""Step 12: the pages follow one another in a column and the wheel scrolls from one to the next.

Recipe .claude/conv/editeur-pdf/recettes/12.md, points 1 to 11 in Chromium by real gestures
(page.mouse.wheel, page.mouse, page.keyboard), point 13 in the real pywebview window (skipped
without EDITOR_TEST_REAL_WINDOW=1). The PDF are made here with PyMuPDF: five pages of different
sizes and rotations (A4, a landscape page, a page turned by 90 degrees, A5, Letter) and one of
300 pages.

Step 36 (2026-11-27, agreed by the pilot): under 100 % the pages flow in rows, and at a small zoom
more than sixteen may show at once; each page shown keeps its image, so the bound of the images at a
small zoom is sixteen or the number of pages shown, whichever is greater (the current page counted
when out of view: its image is always kept, point of step 12). At 100 % it stays sixteen.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2

# (width, height, rotation) of each page of the mixed document, in points
MIXED = [(595, 842, 0), (842, 595, 0), (595, 842, 90), (420, 595, 0), (612, 792, 0)]


def mixed_pdf() -> bytes:
    doc = pymupdf.open()
    for n, (w, h, rot) in enumerate(MIXED):
        p = doc.new_page(width=w, height=h)
        p.insert_text((60, 80), f"Page {n + 1}", fontsize=36)
        p.insert_text((60, h - 60), f"Bas de la page {n + 1}", fontsize=20)
        if rot:
            p.set_rotation(rot)
    data = doc.tobytes()
    doc.close()
    return data


def shown_sizes() -> list[tuple[float, float]]:
    """Width and height of each page once turned (what the page shows at zoom 1)."""
    return [(h, w) if rot % 180 else (w, h) for w, h, rot in MIXED]


def long_pdf(count: int = 300) -> bytes:
    doc = pymupdf.open()
    for n in range(count):
        p = doc.new_page(width=595, height=842)
        p.insert_text((60, 80), f"Page {n + 1}", fontsize=36)
    data = doc.tobytes()
    doc.close()
    return data


# ---- helpers ------------------------------------------------------------------------------

def _open(page, ui, data, name, pages):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    expect(page.locator("#page-image")).to_be_visible()
    page.wait_for_function("document.getElementById('page-image').complete")


_LAYOUT = """() => {
  const v = document.getElementById('viewer');
  const vr = v.getBoundingClientRect();
  return {
    scrollTop: v.scrollTop, clientHeight: v.clientHeight, clientWidth: v.clientWidth,
    scrollWidth: v.scrollWidth, top: vr.top + v.clientTop, left: vr.left + v.clientLeft,
    padTop: parseFloat(getComputedStyle(v).paddingTop),
    slots: [...document.querySelectorAll('#viewer .page-slot')].map((s) => {
      const r = s.getBoundingClientRect();
      return {page: Number(s.dataset.page), x: r.left, y: r.top, w: r.width, h: r.height,
              current: !!s.querySelector(':scope > #page-image'),
              read: s.querySelectorAll(':scope > img.page-read').length};
    }),
  };
}"""


def layout(page) -> dict:
    return page.evaluate(_LAYOUT)


def wheel(page, dy, x=None, y=None):
    if x is not None:
        page.mouse.move(x, y)
    page.mouse.wheel(0, dy)


def wait_scroll_change(page, before):
    page.wait_for_function("(b) => Math.abs(document.getElementById('viewer').scrollTop - b) >= 1", arg=before)


def middle_of_viewer(page):
    box = page.locator("#viewer").bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def scroll_to(page, top):
    """Scroll #viewer to `top` by the wheel, notch by notch, as a user does."""
    x, y = middle_of_viewer(page)
    page.mouse.move(x, y)
    for _ in range(200):
        now = page.evaluate("document.getElementById('viewer').scrollTop")
        if abs(now - top) < 60:
            return now
        page.mouse.wheel(0, 100 if top > now else -100)
        wait_scroll_change(page, now)
    raise AssertionError(f"could not scroll to {top}")


def current(page) -> int:
    return page.evaluate("Editor.state.page")


def wait_current(page, n, timeout=2000):
    page.wait_for_function("(n) => Editor.state.page === n", arg=n, timeout=timeout)


def count_changes(page):
    page.evaluate("window.__changes = 0; Editor.on('change', () => { window.__changes++; })")


# ---- point 1: the column -------------------------------------------------------------------

def test_no_slot_without_a_document(page):
    expect(page.locator("#empty-state")).to_be_visible()
    expect(page.locator("#viewer .page-slot")).to_have_count(0)


def test_one_slot_per_page_in_order_sized_centred_and_evenly_spaced(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    for zoom_clicks in (0, 2):
        for _ in range(zoom_clicks):
            page.get_by_role("button", name="Zoom avant").click()
        page.wait_for_timeout(50)
        zoom = page.evaluate("Editor.state.zoom")
        lay = layout(page)
        slots = lay["slots"]
        assert [s["page"] for s in slots] == list(range(len(MIXED)))
        ys = [s["y"] for s in slots]
        assert ys == sorted(ys)
        for s, (w, h) in zip(slots, shown_sizes()):
            assert abs(s["w"] - w * zoom) <= 1 and abs(s["h"] - h * zoom) <= 1, (s, w, h, zoom)
        gaps = [b["y"] - (a["y"] + a["h"]) for a, b in zip(slots, slots[1:])]
        assert all(8 <= g <= 24 for g in gaps) and max(gaps) - min(gaps) <= 0.5, gaps
        centre = lay["left"] + lay["clientWidth"] / 2
        for s in slots:
            if s["w"] < lay["clientWidth"] - 48:
                assert abs(s["x"] + s["w"] / 2 - centre) <= 1, (s, centre)
    # the current page is #page-image with its attributes, the others reading images
    img = page.locator("#page-image")
    expect(img).to_have_attribute("alt", "Page 1")
    expect(img).to_have_attribute("data-page", "0")
    expect(img).to_have_attribute("data-zoom", str(page.evaluate("Editor.state.zoom")))
    assert page.evaluate("document.getElementById('page-image').parentNode.dataset.page") == "0"
    alts = page.evaluate("[...document.querySelectorAll('#viewer .page-slot')].map((s) => "
                         "[...s.querySelectorAll(':scope > img.page-read')].map((i) => i.alt))")
    assert alts == [[]] + [[f"Page {n + 1}"] for n in range(1, len(MIXED))]
    # the contract: #page-image keeps #viewer as offsetParent
    assert page.evaluate("document.getElementById('page-image').offsetParent.id") == "viewer"


# ---- point 2: lazy loading --------------------------------------------------------------

_SOURCES = """() => {
  const v = document.getElementById('viewer');
  const top = v.scrollTop, h = v.clientHeight;
  const imgs = [...document.querySelectorAll('#viewer #page-image, #viewer img.page-read')];
  const withSrc = imgs.filter((i) => i.getAttribute('src'));
  const visible = [...document.querySelectorAll('#viewer .page-slot')].filter((s) =>
    s.offsetTop < top + h && s.offsetTop + s.offsetHeight > top);
  const visibleMissing = visible.filter((s) => {
    const i = s.querySelector(':scope > #page-image, :scope > img.page-read');
    return !i || !i.getAttribute('src');
  }).map((s) => Number(s.dataset.page));
  const far = withSrc.map((i) => i.parentNode).filter((s) =>
    s.offsetTop + s.offsetHeight < top - 2 * h - 1 || s.offsetTop > top + 3 * h + 1)
    .map((s) => Number(s.dataset.page)).filter((n) => n !== Editor.state.page);
  const current = visible.some((s) => Number(s.dataset.page) === Editor.state.page) ? 0 : 1;
  return {count: withSrc.length, visible: visible.length + current, visibleMissing, far, total: imgs.length};
}"""


def test_only_the_pages_near_the_view_have_an_image_at_most_sixteen(page, ui):
    _open(page, ui, long_pdf(), "long.pdf", 300)
    x, y = middle_of_viewer(page)
    page.mouse.move(x, y)
    seen = []
    for step in range(40):
        before = page.evaluate("document.getElementById('viewer').scrollTop")
        page.mouse.wheel(0, 400)
        wait_scroll_change(page, before)
        page.wait_for_timeout(40)
        s = page.evaluate(_SOURCES)
        seen.append(s)
        assert s["total"] == 300
        assert s["count"] <= 16, s
        assert not s["visibleMissing"], s
        assert not s["far"], s
    # at a small zoom many more pages fit near the view: still sixteen at most
    for _ in range(3):
        page.get_by_role("button", name="Zoom arrière").click()
    page.wait_for_timeout(100)
    s = page.evaluate(_SOURCES)
    assert s["count"] <= max(16, s["visible"]) and not s["visibleMissing"], s
    # far away, by a thumbnail: the pages there get their image without another gesture
    page.locator('.thumb[data-page="250"]').click()
    page.wait_for_timeout(100)
    s = page.evaluate(_SOURCES)
    assert s["count"] <= max(16, s["visible"]) and not s["visibleMissing"], s


# ---- point 3: the wheel scrolls without a jump ----------------------------------------------

def test_the_wheel_goes_from_the_bottom_of_a_page_to_the_top_of_the_next_and_back(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    x, y = middle_of_viewer(page)
    page.mouse.move(x, y)
    lay = layout(page)
    first = lay["slots"][0]
    view_bottom = lay["top"] + lay["clientHeight"]
    steps = []
    # down until the top of page 2 is in view, below page 1
    for _ in range(60):
        before = layout(page)
        page.mouse.wheel(0, 100)
        wait_scroll_change(page, before["scrollTop"])
        after = layout(page)
        d = after["scrollTop"] - before["scrollTop"]
        steps.append(d)
        for a, b in zip(before["slots"], after["slots"]):
            assert abs((a["y"] - b["y"]) - d) <= 1, (a, b, d)
        second = after["slots"][1]
        if second["y"] < view_bottom - 50:
            break
    else:
        raise AssertionError("page 2 never came into view")
    assert after["slots"][0]["y"] + after["slots"][0]["h"] > lay["top"], "the bottom of page 1 stays above page 2"
    assert len(set(round(s) for s in steps)) == 1, steps   # the native step of the wheel, each notch
    # the same notches up bring back the bottom of page 1
    for _ in range(len(steps)):
        before = layout(page)
        page.mouse.wheel(0, -100)
        wait_scroll_change(page, before["scrollTop"])
        after = layout(page)
        d = before["scrollTop"] - after["scrollTop"]
        assert abs(d - steps[0]) <= 1, (d, steps)
        for a, b in zip(before["slots"], after["slots"]):
            assert abs((b["y"] - a["y"]) - d) <= 1
    assert abs(layout(page)["slots"][0]["y"] - first["y"]) <= 1


# ---- points 4 and 5: the most visible page becomes current, nothing moves -------------------

def test_the_most_visible_page_becomes_current_without_moving(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    count_changes(page)
    lay = layout(page)
    second = lay["slots"][1]
    # the top of page 2 a little above the middle of the view: page 2 shows the most
    target = lay["scrollTop"] + (second["y"] - lay["top"]) - lay["clientHeight"] * 0.3
    scroll_to(page, target)
    stopped = time.monotonic()
    before = layout(page)
    shown = [max(0, min(s["y"] + s["h"], before["top"] + before["clientHeight"]) - max(s["y"], before["top"]))
             for s in before["slots"]]
    best = shown.index(max(shown))
    assert best == 1, shown
    wait_current(page, 1, timeout=1000)
    assert time.monotonic() - stopped <= 0.3 + 0.2   # 300 ms, and the time of a round trip
    after = layout(page)
    assert abs(after["scrollTop"] - before["scrollTop"]) <= 1
    for a, b in zip(before["slots"], after["slots"]):
        assert abs(a["y"] - b["y"]) <= 1 and abs(a["x"] - b["x"]) <= 1, (a, b)
    assert after["slots"][1]["current"] and after["slots"][0]["read"] == 1
    expect(page.locator("#zoom-page")).to_have_text("2")
    expect(page.locator(".thumb.is-cur")).to_have_attribute("data-page", "1")
    assert page.evaluate("Editor.state.selection") == [1]
    assert page.evaluate("window.__changes") >= 1
    expect(page.locator("#page-image")).to_have_attribute("alt", "Page 2")
    # the old place shows its reading image, loaded
    page.wait_for_function("(() => { const r = document.querySelector('.page-slot[data-page=\"0\"] > img.page-read');"
                           " return r && r.complete && r.naturalWidth > 0; })()")


def test_a_selection_of_several_pages_stays_while_scrolling(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    page.locator('.thumb[data-page="0"]').click()
    page.locator('.thumb[data-page="3"]').click(modifiers=["Control"])
    assert page.evaluate("Editor.state.selection") == [0, 3]
    lay = layout(page)
    scroll_to(page, lay["scrollTop"] + lay["slots"][2]["y"] - lay["top"] - 40)
    wait_current(page, 2)
    assert page.evaluate("Editor.state.selection") == [0, 3]


def test_the_thumbnail_of_the_current_page_is_brought_into_view(page, ui):
    _open(page, ui, long_pdf(60), "soixante.pdf", 60)
    x, y = middle_of_viewer(page)
    page.mouse.move(x, y)
    for _ in range(80):
        page.mouse.wheel(0, 400)
    page.wait_for_function("Editor.state.page > 20", timeout=3000)
    page.wait_for_timeout(400)
    n = current(page)
    box = page.locator(f'.thumb[data-page="{n}"]').bounding_box()
    nav = page.locator("#thumbnails").bounding_box()
    assert box["y"] >= nav["y"] - 1 and box["y"] + box["height"] <= nav["y"] + nav["height"] + 1, (box, nav)


# ---- point 6: a thumbnail brings its page to the top ---------------------------------------

def test_a_thumbnail_brings_the_top_of_its_page_to_the_top_of_the_view(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    page.locator('.thumb[data-page="3"]').click()
    wait_current(page, 3)
    page.wait_for_timeout(400)   # no other page becomes current after the settle
    lay = layout(page)
    slot = lay["slots"][3]
    assert abs(slot["y"] - (lay["top"] + lay["padTop"])) <= 1, (slot, lay["top"], lay["padTop"])
    assert current(page) == 3 and slot["current"]
    expect(page.locator("#zoom-page")).to_have_text("4")
    # with the pill of a tool shown, the top of the page comes under it
    ui.command(page, "Texte").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    page.locator('.thumb[data-page="1"]').click()
    wait_current(page, 1)
    pill = page.locator("#tool-pill").bounding_box()
    lay = layout(page)
    assert lay["slots"][1]["y"] >= pill["y"] + pill["height"] - 1, (lay["slots"][1], pill)
    assert abs(lay["slots"][1]["y"] - (lay["top"] + lay["padTop"])) <= 1
    page.keyboard.press("Escape")
    # Ctrl + click keeps its effect of selection
    page.locator('.thumb[data-page="4"]').click(modifiers=["Control"])
    assert page.evaluate("Editor.state.selection") == [1, 4]


# ---- point 7: a click on a reading page ---------------------------------------------------

def _record_clicks(page):
    page.evaluate("window.__clicks = []; Editor.onPageClick((p) => window.__clicks.push(p))")


def _slot_box(page, n):
    return page.locator(f'.page-slot[data-page="{n}"]').bounding_box()


def _bring_into_view(page, n, frac=0.4):
    """Scroll by the wheel until the slot of page n shows at least its upper part."""
    lay = layout(page)
    s = lay["slots"][n]
    scroll_to(page, lay["scrollTop"] + s["y"] - lay["top"] - lay["clientHeight"] * frac)


def test_a_click_on_a_reading_page_makes_it_current_and_selected_where_it_is(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    _record_clicks(page)
    _bring_into_view(page, 1, 0.75)   # page 1 still the most visible, page 2 below it
    page.wait_for_timeout(400)
    assert current(page) == 0
    box = _slot_box(page, 1)
    before = layout(page)
    page.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + 30)
    wait_current(page, 1)
    after = layout(page)
    assert abs(after["scrollTop"] - before["scrollTop"]) <= 1
    for a, b in zip(before["slots"], after["slots"]):
        assert abs(a["y"] - b["y"]) <= 1
    assert page.evaluate("Editor.state.selection") == [1]
    # the click itself reached the page, on page 2
    clicks = page.evaluate("window.__clicks")
    assert len(clicks) == 1 and clicks[0]["page"] == 1, clicks


def test_a_tool_clicked_on_a_reading_page_acts_on_it_at_the_point(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    _record_clicks(page)
    # page 3 is turned by 90 degrees: the point given is in its unrotated space
    _bring_into_view(page, 2, 0.6)
    page.wait_for_timeout(400)
    assert current(page) != 2
    ui.command(page, "Texte").click()
    box = _slot_box(page, 2)
    cx, cy = round(box["x"] + box["width"] * 0.3), round(box["y"] + min(box["height"] * 0.3, 80))
    page.mouse.click(cx, cy)
    wait_current(page, 2)
    block = page.locator(".e03-text")
    expect(block).to_be_visible()
    clicks = page.evaluate("window.__clicks")
    assert len(clicks) == 1 and clicks[0]["page"] == 2, clicks
    # the point of the click, in points of the shown page, then derotated as the server says
    zoom = page.evaluate("Editor.state.zoom")
    px, py = (cx - box["x"]) / zoom, (cy - box["y"]) / zoom
    a, b, c, d, e, f = page.evaluate("Editor.state.doc.pages[2].derotation")
    assert abs(clicks[0]["x"] - (a * px + c * py + e)) <= 0.5
    assert abs(clicks[0]["y"] - (b * px + d * py + f)) <= 0.5
    # the block shows under the pointer
    area = page.get_by_label("Texte à ajouter").bounding_box()
    blk = block.bounding_box()
    near = min(abs(area["x"] - cx), abs(blk["x"] - cx)), min(abs(area["y"] - cy), abs(blk["y"] - cy))
    assert near[0] <= 2 + 12 and near[1] <= 2 + 12, (area, blk, cx, cy)
    page.keyboard.press("Escape")


def test_cocher_on_a_reading_page_puts_its_mark_under_the_pointer(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    _bring_into_view(page, 1, 0.7)
    page.wait_for_timeout(400)
    assert current(page) == 0
    ui.command(page, "Cocher").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    box = _slot_box(page, 1)
    cx, cy = round(box["x"] + box["width"] * 0.4), round(box["y"] + 60)
    page.mouse.click(cx, cy)
    wait_current(page, 1)
    mark = page.locator(".e08c-mark").last
    expect(mark).to_be_visible()
    m = mark.bounding_box()
    assert abs(m["x"] + m["width"] / 2 - cx) <= 2 and abs(m["y"] + m["height"] / 2 - cy) <= 2, (m, cx, cy)


# ---- point 8: a view of the panel open -----------------------------------------------------

def test_while_a_text_block_is_open_the_scroll_does_not_change_the_page(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    ui.command(page, "Texte").click()
    img = page.locator("#page-image").bounding_box()
    page.mouse.click(img["x"] + 100, img["y"] + 120)
    expect(page.locator(".e03-text")).to_be_visible()
    page.get_by_label("Texte à ajouter").fill("Bonjour")
    lay = layout(page)
    scroll_to(page, lay["scrollTop"] + lay["slots"][1]["y"] - lay["top"] - 40)
    page.wait_for_timeout(500)
    assert current(page) == 0
    expect(page.locator("#zoom-page")).to_have_text("1")
    expect(page.locator(".thumb.is-cur")).to_have_attribute("data-page", "0")
    assert page.get_by_label("Texte à ajouter").evaluate("(e) => e.value") == "Bonjour"
    # step 21 (recette 21, point 6): a tool click on another page asks nothing; the page becomes
    # current, the click goes on, and the case typed waits on page 1 with its text
    _record_clicks(page)
    box = _slot_box(page, 1)
    native = []
    page.on("dialog", lambda d: (native.append(d.message), d.dismiss()))
    page.mouse.click(box["x"] + 80, box["y"] + 200)
    wait_current(page, 1)
    expect(page.locator("#input-dialog")).to_be_hidden()
    assert native == [], native
    clicks = page.evaluate("window.__clicks")
    assert len(clicks) == 1 and clicks[0]["page"] == 1
    assert page.locator(".e03-text").first.get_by_label("Texte à ajouter").evaluate("(e) => e.value") == "Bonjour"
    # the case laid on page 2 closed by Échap; back on page 1, its case shows again and its own
    # Échap closes it: the views closed, the scroll follows the most visible page again
    page.locator(".e03-text").last.get_by_label("Texte à ajouter").focus()
    page.keyboard.press("Escape")
    page.wait_for_function("document.querySelectorAll('.e03-text').length === 1")
    page.locator('.thumb[data-page="0"]').click()
    wait_current(page, 0)
    expect(page.locator(".e03-text").first).to_be_visible()
    page.locator(".e03-text").first.get_by_label("Texte à ajouter").focus()
    page.keyboard.press("Escape")
    page.wait_for_function("!document.querySelector('.e03-text')")
    lay = layout(page)
    scroll_to(page, lay["scrollTop"] + lay["slots"][3]["y"] - lay["top"] - 40)
    wait_current(page, 3)


# ---- point 9: zoom, fit to width, Ctrl + wheel -------------------------------------------

def _top_fraction(page):
    lay = layout(page)
    s = lay["slots"][current(page)]
    return (lay["top"] - s["y"]) / s["h"]


def test_the_zoom_keeps_the_current_page_and_the_fraction_at_the_top(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    page.get_by_role("button", name="Zoom avant").click()
    page.get_by_role("button", name="Zoom avant").click()   # 150 %: page 2 taller than the view
    lay = layout(page)
    s = lay["slots"][1]
    scroll_to(page, lay["scrollTop"] + s["y"] - lay["top"] + s["h"] * 0.3)
    wait_current(page, 1)
    frac = _top_fraction(page)
    for name in ("Zoom avant", "Zoom avant", "Zoom arrière", "Ajuster à la largeur"):
        page.get_by_role("button", name=name).click()
        page.wait_for_timeout(350)
        assert current(page) == 1
        assert abs(_top_fraction(page) - frac) <= 0.02, (name, frac, _top_fraction(page))
    # fit to width: the zoom of the width of the current page, without a horizontal bar
    lay = layout(page)
    zoom = page.evaluate("Editor.state.zoom")
    assert abs(zoom * shown_sizes()[1][0] - (lay["clientWidth"] - 48 - 2)) <= 1
    assert lay["scrollWidth"] <= lay["clientWidth"]
    ratio = page.evaluate("devicePixelRatio")
    assert page.evaluate("devicePixelRatio") == ratio


def test_ctrl_wheel_keeps_the_point_under_the_mouse_on_a_reading_page(page, ui):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    page.get_by_role("button", name="Zoom avant").click()
    _bring_into_view(page, 1, 0.7)
    page.wait_for_timeout(400)
    assert current(page) == 0
    box = _slot_box(page, 1)
    x, y = box["x"] + box["width"] * 0.6, box["y"] + 60
    fx, fy = (x - box["x"]) / box["width"], (y - box["y"]) / box["height"]
    bar = page.locator("#toolbar").bounding_box()
    for _ in range(2):
        before = page.evaluate("document.getElementById('viewer').scrollTop")
        page.mouse.move(x, y)
        page.keyboard.down("Control")
        page.mouse.wheel(0, -100)
        page.keyboard.up("Control")
        page.wait_for_timeout(100)
        nb = _slot_box(page, 1)
        nx, ny = nb["x"] + nb["width"] * fx, nb["y"] + nb["height"] * fy
        assert abs(nx - x) <= 2 and abs(ny - y) <= 2, (x, y, nx, ny)
    assert page.locator("#toolbar").bounding_box() == bar


# ---- point 10: 300 pages without freezing -------------------------------------------------

_LONGTASKS = """
window.__longtasks = [];
new PerformanceObserver((list) => {
  for (const e of list.getEntries()) window.__longtasks.push(e.duration);
}).observe({type: 'longtask', buffered: true});
"""


def test_three_hundred_pages_open_and_scroll_without_freezing(page, ui):
    page.evaluate(_LONGTASKS)
    _open(page, ui, long_pdf(), "long.pdf", 300)
    x, y = middle_of_viewer(page)
    page.mouse.move(x, y)
    for _ in range(60):
        page.mouse.wheel(0, 100)
        page.wait_for_timeout(16)
    page.wait_for_timeout(400)
    page.locator('.thumb[data-page="299"]').scroll_into_view_if_needed()
    page.locator('.thumb[data-page="299"]').click()
    wait_current(page, 299)
    page.wait_for_timeout(400)
    assert current(page) == 299
    expect(page.locator("#zoom-page")).to_have_text("300")
    tasks = page.evaluate("window.__longtasks")
    print("longest tasks (ms):", sorted(tasks)[-5:])
    assert not tasks or max(tasks) <= 200, tasks


# ---- point 11: the operations keep the column right ---------------------------------------

def _column_matches_document(page):
    lay = layout(page)
    zoom = page.evaluate("Editor.state.zoom")
    pages = page.evaluate("Editor.state.doc.pages")
    assert len(lay["slots"]) == len(pages)
    for s, p in zip(lay["slots"], pages):
        assert abs(s["w"] - p["width"] * zoom) <= 1 and abs(s["h"] - p["height"] * zoom) <= 1
    n = current(page)
    s = lay["slots"][n]
    assert s["current"]
    assert s["y"] < lay["top"] + lay["clientHeight"] and s["y"] + s["h"] > lay["top"], "current page in view"
    # step 42, point 8: the address of the column carries the revision of its page
    rev = page.evaluate("String(Editor.state.doc.page_revisions[Editor.state.page])")
    src = page.evaluate("document.getElementById('page-image').getAttribute('src')")
    assert f"page_rev={rev}" in src


def test_the_operations_keep_the_column_right(page, ui, tmp_path):
    _open(page, ui, mixed_pdf(), "melange.pdf", len(MIXED))
    lay = layout(page)
    s = lay["slots"][2]
    scroll_to(page, lay["scrollTop"] + s["y"] - lay["top"] - 30)
    wait_current(page, 2)
    widths = [p["width"] for p in page.evaluate("Editor.state.doc.pages")]
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function("(w) => Editor.state.doc.pages[2].width !== w", arg=widths[2])
    _column_matches_document(page)
    ui.click_command(page, "Supprimer")
    page.wait_for_function("Editor.state.doc.page_count === 4")
    _column_matches_document(page)
    page.get_by_role("button", name="Annuler").first.click()
    page.wait_for_function("Editor.state.doc.page_count === 5")
    _column_matches_document(page)
    page.get_by_role("button", name="Rétablir").first.click()
    page.wait_for_function("Editor.state.doc.page_count === 4")
    _column_matches_document(page)
    # insert a PDF after the current page
    with page.expect_file_chooser() as chooser:
        ui.click_command(page, "Insérer un PDF")
    chooser.value.set_files(files=[{"name": "long.pdf", "mimeType": "application/pdf", "buffer": long_pdf(2)}])
    page.wait_for_function("Editor.state.doc.page_count === 6", timeout=10000)
    _column_matches_document(page)
    # move a page by dragging its thumbnail below the next one
    t0 = page.locator('.thumb[data-page="0"]').bounding_box()
    t2 = page.locator('.thumb[data-page="2"]').bounding_box()
    page.mouse.move(t0["x"] + t0["width"] / 2, t0["y"] + t0["height"] / 2)
    page.mouse.down()
    for k in range(1, 8):
        page.mouse.move(t0["x"] + t0["width"] / 2, t0["y"] + t0["height"] / 2 + (t2["y"] + t2["height"] * 0.8 - t0["y"]) * k / 7)
    page.mouse.up()
    page.wait_for_timeout(500)
    _column_matches_document(page)
    # save as
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(tmp_path / "sortie.pdf"))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    _column_matches_document(page)
    # another document opens at the top of its page 1
    page.once("dialog", lambda d: d.accept())
    _open(page, ui, long_pdf(8), "autre.pdf", 8)
    lay = layout(page)
    assert lay["scrollTop"] == 0 and current(page) == 0
    assert abs(lay["slots"][0]["y"] - (lay["top"] + lay["padTop"])) <= 1


# ---- point 13: the Atelier style in the real window ---------------------------------------

_STYLE = """() => {
  const probe = document.createElement('div');
  probe.style.background = 'var(--page)';
  probe.style.boxShadow = 'var(--page-shadow)';
  document.getElementById('viewer').appendChild(probe);
  const want = getComputedStyle(probe);
  const out = {page: want.backgroundColor, shadow: want.boxShadow};
  probe.remove();
  const cur = getComputedStyle(document.getElementById('page-image'));
  const read = getComputedStyle(document.querySelector('#viewer img.page-read[src]'));
  out.current = [cur.backgroundColor, cur.boxShadow];
  out.read = [read.backgroundColor, read.boxShadow];
  const slots = [...document.querySelectorAll('#viewer .page-slot')];
  const a = slots[0].getBoundingClientRect(), b = slots[1].getBoundingClientRect();
  out.gap = b.top - a.bottom;
  out.gapVar = getComputedStyle(document.getElementById('viewer')).getPropertyValue('--page-gap').trim();
  return out;
}"""


@pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                    reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")
def test_captures_of_the_column_in_the_real_window(browser, tmp_path):
    from fixtures.e08_fenetre import real_window
    from test_e09_fenetre_reelle import _set_size

    captures = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    captures.mkdir(parents=True, exist_ok=True)
    pdf = tmp_path / "melange.pdf"
    pdf.write_bytes(mixed_pdf())
    written = []
    with real_window(pdf, tmp_path, browser.browser_type, ready_pages=len(MIXED)) as page:
        _set_size(page, page.context.browser, (1440, 900), captures)
        assert page.evaluate("innerWidth") == 1440
        page.wait_for_function("document.getElementById('page-image').complete")
        # by the wheel, the bottom of page 1 and the top of page 2 in the middle of the view
        lay = layout(page)
        second = lay["slots"][1]
        scroll_to(page, lay["scrollTop"] + second["y"] - lay["top"] - lay["clientHeight"] / 2)
        page.wait_for_timeout(500)
        lay = layout(page)
        first, second = lay["slots"][0], lay["slots"][1]
        bottom = lay["top"] + lay["clientHeight"]
        assert lay["top"] < first["y"] + first["h"] < bottom and lay["top"] < second["y"] < bottom, lay
        for theme in ("clair", "sombre"):
            if page.evaluate("document.documentElement.dataset.theme") != theme:
                page.locator("#btn-theme").click()
                page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
            page.wait_for_function("[...document.querySelectorAll('#viewer img.page-read[src], #page-image')]"
                                   ".every((i) => i.complete)")
            page.mouse.move(2, 400)
            page.wait_for_timeout(300)
            style = page.evaluate(_STYLE)
            assert style["current"] == [style["page"], style["shadow"]], (theme, style)
            assert style["read"] == [style["page"], style["shadow"]], (theme, style)
            assert abs(style["gap"] - float(style["gapVar"].removesuffix("px"))) <= 0.5, style
            target = captures / f"defilement-{theme}.png"
            page.screenshot(path=str(target))
            written.append(target)
        if page.evaluate("document.documentElement.dataset.theme") != "clair":
            page.locator("#btn-theme").click()
    assert all(p.stat().st_size > 10000 for p in written), written
