"""Step 42, the page (recette 42, points 8 to 11): the images of a page follow the revision of
that page, and the images already rendered are kept in memory.

« The revision of a page » is ``Editor.state.doc.page_revisions[i]`` (``document.info()``); the
address of an image carries it (``page_rev``). An operation that declares one page is made here
by the engine itself, in the process of the test server (``document.apply(..., pages=[k])``),
then the page reads the document again (``Editor.refresh``), so the gesture is the same whatever
the operation; the operations of the panel declare their pages since phase C of the step
(tests/test_e42_appelants.py, and 32/B02 for a rotation from the panel).

Each element shown is marked by a property of the test (``__e42``) before the gesture: an
element kept is the same object after it, never one made again.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pymupdf
import pytest

from app.engine import document

PAGES = 23


def _pdf(n: int = PAGES) -> bytes:
    doc = pymupdf.open()
    for i in range(n):
        p = doc.new_page(width=595, height=842)
        p.insert_text((60, 90), f"Page {i + 1}", fontsize=40)
    data = doc.tobytes()
    doc.close()
    return data


def _open(page, ui, data=None, name="e42.pdf", n=PAGES):
    ui.open_bytes(page, name, data or _pdf(n))
    ui.wait_open(page, name, n)
    _settled(page)


# the thumbnails are loaded lazily: only those in view of #thumbnails are waited for
_ALL_LOADED = """() => {
  const nav = document.getElementById('thumbnails').getBoundingClientRect();
  const inView = (i) => { const r = i.getBoundingClientRect();
    return r.height > 0 && r.bottom > nav.top && r.top < nav.bottom; };
  const imgs = [document.getElementById('page-image'),
                ...document.querySelectorAll('#viewer img.page-read[src]'),
                ...[...document.querySelectorAll('#thumbnails .thumb img[src]')].filter(inView)];
  return !document.querySelector('#thumbnails .thumb img[data-src]')
    && imgs.every((i) => i.complete && i.naturalWidth > 0);
}"""


def _settled(page):
    page.wait_for_function(_ALL_LOADED, timeout=20000)


def _images(urls):
    return [u for u in urls if "/api/document/page/" in u]


def _q(url):
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def _page_no(url):
    return int(urlparse(url).path.rsplit("/", 1)[1].split(".")[0])


_MARK = """() => {
  let n = 0;
  for (const i of [document.getElementById('page-image'),
                   ...document.querySelectorAll('#viewer img.page-read[src]'),
                   ...document.querySelectorAll('#thumbnails .thumb img')]) i.__e42 = ++n;
}"""

_SHOWN = """() => ({
  current: { mark: document.getElementById('page-image').__e42 || 0,
             src: document.getElementById('page-image').getAttribute('src'),
             page: Number(document.getElementById('page-image').dataset.page) },
  reads: [...document.querySelectorAll('#viewer img.page-read[src]')].map((i) => ({
    page: Number(i.parentNode.dataset.page), mark: i.__e42 || 0, src: i.getAttribute('src') })),
  thumbs: [...document.querySelectorAll('#thumbnails .thumb img')].map((i) => ({
    page: Number(i.closest('.thumb').dataset.page), mark: i.__e42 || 0,
    src: i.getAttribute('src') || i.dataset.src })),
})"""


def _apply_on(page, k: int):
    """An operation on page k only, declared as such, then the page reads the document."""
    def mark(d):
        d[k].draw_rect(pymupdf.Rect(100, 300, 400, 500), color=(1, 0, 0), fill=(1, 0, 0))
    document.apply("e42_mark", mark, pages=[k])
    page.evaluate("Editor.refresh()")
    _settled(page)


def _wheel_to(page, top: bool):
    """Scroll #viewer by the wheel to its top or its bottom, waiting for each step."""
    box = page.locator("#viewer").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    for _ in range(400):
        now = page.evaluate("document.getElementById('viewer').scrollTop")
        end = 0 if top else page.evaluate(
            "(() => { const v = document.getElementById('viewer'); return v.scrollHeight - v.clientHeight; })()")
        if abs(now - end) < 2:
            break
        page.mouse.wheel(0, -700 if top else 700)
        page.wait_for_function("(b) => document.getElementById('viewer').scrollTop !== b", arg=now, timeout=5000)
        page.wait_for_timeout(30)
    page.wait_for_timeout(400)  # the settling of the current page (SETTLE_MS) and loadNear


# ---- point 8: an operation on one page asks only that page ---------------------------------

def test_an_operation_on_one_page_asks_only_its_images_and_keeps_the_others(page, ui):
    _open(page, ui)
    page.evaluate(_MARK)
    before = page.evaluate(_SHOWN)
    revs = page.evaluate("Editor.state.doc.page_revisions")
    k = 1  # a reading page near the view, not the current one
    assert any(r["page"] == k for r in before["reads"]), before["reads"]
    page.requests.clear()
    _apply_on(page, k)
    asked = _images(page.requests)
    after = page.evaluate(_SHOWN)
    now = page.evaluate("Editor.state.doc.page_revisions")
    assert [i for i, (a, b) in enumerate(zip(revs, now)) if a != b] == [k]
    # at most the page and its thumbnail (two thumbnails would be the most: recette 12)
    assert len(asked) <= 3 and {_page_no(u) for u in asked} == {k}, asked
    assert all(_q(u)["page_rev"] == str(now[k]) for u in asked), asked
    # every other image is the same element with the same address: nothing blinks
    assert after["current"]["mark"] == before["current"]["mark"]
    assert after["current"]["src"] == before["current"]["src"]
    kept = {r["page"]: r for r in before["reads"] if r["page"] != k}
    for r in after["reads"]:
        if r["page"] in kept:
            assert (r["mark"], r["src"]) == (kept[r["page"]]["mark"], kept[r["page"]]["src"]), r
        if r["page"] == k:
            assert _q(r["src"])["page_rev"] == str(now[k])
    thumbs = {t["page"]: t for t in before["thumbs"]}
    for t in after["thumbs"]:
        if t["page"] != k:
            assert (t["mark"], t["src"]) == (thumbs[t["page"]]["mark"], thumbs[t["page"]]["src"]), t
        else:
            assert t["mark"] != thumbs[k]["mark"] and _q(t["src"])["page_rev"] == str(now[k])


def test_an_operation_on_the_current_page_asks_it_again(page, ui):
    _open(page, ui)
    current = page.evaluate("Editor.state.page")
    page.requests.clear()
    _apply_on(page, current)
    asked = _images(page.requests)
    now = page.evaluate("Editor.state.doc.page_revisions")
    assert {_page_no(u) for u in asked} == {current} and len(asked) <= 3, asked
    src = page.evaluate("document.getElementById('page-image').getAttribute('src')")
    assert _q(src)["page_rev"] == str(now[current])


def test_an_address_names_the_revision_of_its_page_alone(page, ui):
    _open(page, ui, n=3)
    doc = page.evaluate("Editor.state.doc")
    shown = page.evaluate(_SHOWN)
    for s in [shown["current"], *shown["reads"], *shown["thumbs"]]:
        q = _q(s["src"])
        assert "rev" not in q and q["page_rev"] == str(doc["page_revisions"][_page_no(s["src"])]), s
    # Editor.imageUrl, read by print.js, keeps the revision of the document (17/B01)
    printed = _q(page.evaluate("Editor.imageUrl(0, 1)"))
    assert printed["rev"] == str(doc["revision"]) and "page_rev" not in printed


# ---- point 9: the memory of the images -----------------------------------------------------

def test_back_from_a_scroll_of_the_whole_document_asks_no_image(page, ui):
    _open(page, ui)
    _wheel_to(page, top=False)
    _settled(page)
    page.requests.clear()
    _wheel_to(page, top=True)
    _settled(page)
    asked = _images(page.requests)
    assert asked == [], f"{len(asked)} images asked again on the way back: {[_page_no(u) for u in asked]}"
    kept = page.evaluate("Editor._kept()")
    assert 0 < kept["count"] <= kept["max"] and kept["bytes"] <= kept["maxBytes"], kept


def test_the_memory_keeps_its_bound(page, ui):
    _open(page, ui)
    _wheel_to(page, top=False)
    kept = page.evaluate("Editor._kept()")
    assert kept["max"] == 48 and kept["maxBytes"] == 240 * 1024 * 1024
    assert kept["count"] <= kept["max"] and kept["bytes"] <= kept["maxBytes"]


# ---- point 10: zoom and document ---------------------------------------------------------------

_ZOOMS = """() => [document.getElementById('page-image'),
                   ...document.querySelectorAll('#viewer img.page-read[src]')]
  .map((i) => new URLSearchParams(i.getAttribute('src').split('?')[1]).get('zoom'))"""


def test_a_zoom_never_shows_an_image_of_another_zoom(page, ui):
    _open(page, ui, n=6)
    first = page.evaluate("Editor.state.zoom")
    page.evaluate("Editor.setZoom(Editor.state.zoom * 1.5)")
    _settled(page)
    z = page.evaluate("(Editor.state.zoom * (window.devicePixelRatio || 1)).toFixed(4)")
    assert set(page.evaluate(_ZOOMS)) == {z}
    page.requests.clear()
    page.evaluate("(z) => Editor.setZoom(z)", first)
    _settled(page)
    z0 = page.evaluate("(Editor.state.zoom * (window.devicePixelRatio || 1)).toFixed(4)")
    assert set(page.evaluate(_ZOOMS)) == {z0}
    # back to the first zoom: the images of that zoom come from the memory
    assert _images(page.requests) == [], _images(page.requests)


def test_another_document_never_shows_an_image_of_the_one_before_and_closing_empties_the_memory(page, ui):
    _open(page, ui, n=6)
    _wheel_to(page, top=False)
    old = set(page.evaluate("Editor.state.doc.page_revisions"))
    _open(page, ui, _pdf(4), "autre.pdf", 4)
    shown = page.evaluate(_SHOWN)
    revs = set(_q(s["src"])["page_rev"] for s in [shown["current"], *shown["reads"], *shown["thumbs"]])
    assert revs and not revs & {str(r) for r in old}
    kept = page.evaluate("Editor._kept()")
    assert kept["count"] <= 4
    page.evaluate("Editor.closeDocument()")
    page.wait_for_function("!Editor.state.doc")
    assert page.evaluate("Editor._kept()")["count"] == 0
    # every image counts but the logo of the home screen (step 76), named with its file
    left = """[...document.querySelectorAll('#viewer img[src], #thumbnails img')]
        .filter((i) => !i.matches('#empty-state > img.empty-logo[src="/static/logo.png"]')).length"""
    assert page.evaluate(left) == 0


# ---- point 6 of the engine seen from the page: a stale image is never kept --------------------

def test_the_memory_never_holds_an_image_of_a_page_revision_gone(page, ui):
    _open(page, ui)
    _wheel_to(page, top=False)
    _wheel_to(page, top=True)
    with document.locked() as doc:
        count = doc.page_count
    document.apply("e42_all", lambda d: [d[i].draw_rect(pymupdf.Rect(10, 10, 20, 20)) for i in range(count)])
    page.evaluate("Editor.refresh()")
    _settled(page)
    now = {str(r) for r in page.evaluate("Editor.state.doc.page_revisions")}
    shown = page.evaluate(_SHOWN)
    for s in [shown["current"], *shown["reads"], *shown["thumbs"]]:
        assert _q(s["src"])["page_rev"] in now, s


# ---- point 4 seen from the page: an address follows its revision, not its rank -------------------

_FETCH = """async (u) => { const r = await fetch(u, { cache: 'no-store' });
  const b = new Uint8Array(await r.arrayBuffer()); let h = 0;
  for (let i = 0; i < b.length; i++) h = (h * 31 + b[i]) | 0;
  return { status: r.status, hash: h, size: b.length }; }"""


def test_an_address_kept_stays_valid_after_a_move_of_pages(page, ui):
    _open(page, ui, n=5)
    revs = page.evaluate("Editor.state.doc.page_revisions")
    shown = page.evaluate(_SHOWN)
    old = {t["page"]: t["src"] for t in shown["thumbs"]}
    before = {i: page.evaluate(_FETCH, old[i]) for i in old}
    order = [4, 0, 1, 2, 3]
    document.apply("e42_move", lambda d: d.select(order), pages=[], order=order)
    page.requests.clear()
    page.evaluate("Editor.refresh()")
    _settled(page)
    now = page.evaluate("Editor.state.doc.page_revisions")
    assert now == [revs[o] for o in order]
    # no image loaded before is asked again: each page moved keeps its image (a page that had
    # no image at a zoom, far from the view, may be asked at it now)
    had = {(_q(s["src"])["page_rev"], _q(s["src"])["zoom"])
           for s in [shown["current"], *shown["reads"], *shown["thumbs"]]}
    again = [u for u in _images(page.requests) if (_q(u)["page_rev"], _q(u)["zoom"]) in had]
    assert again == [], again
    # every image of before, at its address of before (its rank of before), is still served
    for i, u in old.items():
        assert page.evaluate(_FETCH, u) == before[i] and before[i]["status"] == 200, (i, u)
    after = page.evaluate(_SHOWN)
    for t in after["thumbs"]:
        assert _q(t["src"])["page_rev"] == str(now[t["page"]]), t


def test_a_stale_address_of_the_memory_gets_a_409_and_never_shows_another_state(page, ui):
    _open(page, ui, n=4)
    current = page.evaluate("Editor.state.page")
    stale = page.evaluate("document.getElementById('page-image').getAttribute('src')")
    answers = []
    page.on("response", lambda r: answers.append((r.url, r.status)) if "/api/document/page/" in r.url else None)
    _apply_on(page, current)  # no page carries the revision of `stale` any more
    now = page.evaluate("Editor.state.doc.page_revisions")
    assert _q(stale)["page_rev"] not in {str(r) for r in now}
    assert page.evaluate(_FETCH, stale)["status"] == 409
    answers.clear()
    # the browser asks again an address taken from the memory: the server answers 409, the page
    # shows no image of it and asks the page at its address of now
    page.evaluate("(u) => { document.getElementById('page-image').src = u; }", stale)
    page.wait_for_function(
        """(r) => { const i = document.getElementById('page-image');
          return new URLSearchParams(i.getAttribute('src').split('?')[1]).get('page_rev') === r
            && i.complete && i.naturalWidth > 0; }""", arg=str(now[current]), timeout=20000)
    gone = _q(stale)["page_rev"]
    assert any(s == 409 and _q(u).get("page_rev") == gone for u, s in answers), answers
    kept = page.evaluate("Editor._kept()")
    assert kept["count"] <= kept["max"]
    assert page.evaluate(
        """(s) => ![...document.querySelectorAll('#viewer img[src], #thumbnails img[src]')]
             .some((i) => i.getAttribute('src') === s && i.complete && i.naturalWidth > 0)""", stale)


def test_a_change_of_screen_density_never_shows_an_image_of_the_other_density(page, ui):
    _open(page, ui, n=6)
    first = page.evaluate("window.devicePixelRatio")
    other = first * 2
    page.evaluate("(d) => Object.defineProperty(window, 'devicePixelRatio', { get: () => d, configurable: true })", other)
    page.evaluate("Editor.refresh()")
    _settled(page)
    z = page.evaluate("(Editor.state.zoom * window.devicePixelRatio).toFixed(4)")
    assert set(page.evaluate(_ZOOMS)) == {z}
    page.evaluate("(d) => Object.defineProperty(window, 'devicePixelRatio', { get: () => d, configurable: true })", first)
    page.evaluate("Editor.refresh()")
    _settled(page)
    z0 = page.evaluate("(Editor.state.zoom * window.devicePixelRatio).toFixed(4)")
    assert z0 != z and set(page.evaluate(_ZOOMS)) == {z0}


# ---- point 11: the layers stay on the image ---------------------------------------------------

def test_the_layers_get_their_load_after_an_operation_that_keeps_the_image(page, ui):
    _open(page, ui)
    page.evaluate("""() => { window.__e42loads = 0;
      document.getElementById('page-image').addEventListener('load', () => window.__e42loads++); }""")
    box = page.locator("#page-image").bounding_box()
    _apply_on(page, 1)
    page.wait_for_function("window.__e42loads > 0")
    assert page.locator("#page-image").bounding_box() == box
