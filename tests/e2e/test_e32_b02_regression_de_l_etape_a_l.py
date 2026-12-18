"""Step 32, B02: at the opening of a scan, the first page images came later than in 1.15.

Since tour 1 of the step, ``render_png`` encodes off the lock: the twelve images the page asks
together at the opening (ten thumbnails, two pages) were encoded in parallel, and the
thumbnails took the processor from the page (median 409 ms against 303 ms for the two first
page images, real window of the exe, 10 scanned pages). The cause in the page:
``renderThumbnails`` (``app/static/core.js``) set the source of every thumbnail before
``renderPage`` set the one of ``#page-image``.

Expected (solution 9 of the research): the thumbnails are asked only once the image of the
current page has loaded, or failed, at the opening as after an operation that asks the images
again (« Tourner à droite »). A thumbnail never stays without its image: the current image
failing releases them, and a document closed or replaced in between asks nothing for the
document gone.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect

from fixtures import e01_pdfs

THUMB_ZOOM = "0.2000"   # THUMB_ZOOM of core.js, as imageUrl writes it

_ALL_THUMBS_SHOWN = """(rev) => {
  const imgs = [...document.querySelectorAll('#thumbnails .thumb img')];
  return imgs.length > 0 && imgs.every((i) => i.complete && i.naturalWidth > 0
    // step 42, point 8: a thumbnail carries the revision of its page
    && (rev === null || (i.getAttribute('src') || '').includes(
      '&page_rev=' + Editor.state.doc.page_revisions[Number(i.closest('.thumb').dataset.page)] + '&')));
}"""


def _query(url: str) -> dict:
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def _image(url: str) -> bool:
    return "/api/document/page/" in url and ".png" in url


def _is_thumb(url: str) -> bool:
    return _query(url).get("zoom") == THUMB_ZOOM


def _page_no(url: str) -> int:
    return int(urlparse(url).path.rsplit("/", 1)[1].split(".")[0])


def _record(page) -> list[tuple[str, str]]:
    """Every page image asked, then finished or failed, in the order the browser tells it."""
    events: list[tuple[str, str]] = []
    page.on("request", lambda r: _image(r.url) and events.append(("asked", r.url)))
    page.on("requestfinished", lambda r: _image(r.url) and events.append(("done", r.url)))
    page.on("requestfailed", lambda r: _image(r.url) and events.append(("done", r.url)))
    return events


def _thumbs_before_page(events, page_url: str) -> list[str]:
    """The thumbnails asked before the image of the current page was over."""
    done = next((n for n, (kind, url) in enumerate(events) if kind == "done" and url == page_url), None)
    early = [url for n, (kind, url) in enumerate(events)
             if kind == "asked" and _is_thumb(url) and (done is None or n < done)]
    return [f"page {_page_no(u) + 1} rev {_query(u).get('rev')}" for u in early]


def _thumbs_all_shown(page, rev=None) -> None:
    page.wait_for_function(_ALL_THUMBS_SHOWN, arg=rev, timeout=15000)


def test_thumbnails_wait_for_the_current_page_at_opening_and_after_a_rotation(page, ui):
    events = _record(page)
    faults: dict[str, list[str]] = {}

    ui.open_bytes(page, "trois.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois.pdf", 3)
    _thumbs_all_shown(page)
    current = page.evaluate("document.getElementById('page-image').src")
    assert not _is_thumb(current) and ("done", current) in events, (current, events)
    faults["opening"] = _thumbs_before_page(events, current)

    events.clear()
    rev = page.evaluate("Editor.state.doc.revision")
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function("(r) => Editor.state.doc && Editor.state.doc.revision > r", arg=rev)
    rev = page.evaluate("Editor.state.doc.revision")
    _thumbs_all_shown(page, rev)
    current = page.evaluate("document.getElementById('page-image').src")
    # step 42, point 8: the image of the page carries the revision of its page
    page_rev = page.evaluate("Editor.state.doc.page_revisions[Editor.state.page]")
    assert f"&page_rev={page_rev}&" in current and ("done", current) in events, (current, events)
    faults["rotation"] = _thumbs_before_page(events, current)
    asked = sorted(_page_no(u) for k, u in events if k == "asked" and _is_thumb(u))
    # step 42, point 8: only the thumbnail of the page turned is asked again, once
    assert asked == [page.evaluate("Editor.state.page")], asked

    faults = {k: v for k, v in faults.items() if v}
    assert not faults, f"thumbnails asked before the image of the current page was over: {faults}"


def test_thumbnails_get_their_image_when_the_current_page_image_fails(page, ui):
    page.route("**/api/document/page/*", lambda route: route.continue_()
               if _is_thumb(route.request.url) else route.abort())
    ui.open_bytes(page, "trois.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois.pdf", 3)
    _thumbs_all_shown(page)
    assert page.evaluate("document.getElementById('page-image').naturalWidth") == 0


def _hold_page_images(page):
    """Holds the images of the page (not the thumbnails) while ``gate['hold']``."""
    held, gate = [], {"hold": True}

    def handle(route):
        if gate["hold"] and not _is_thumb(route.request.url):
            held.append(route)
        else:
            route.continue_()

    page.route("**/api/document/page/*", handle)
    return held, gate


def _wait_held(page, held) -> None:
    for _ in range(200):
        if held:
            return
        page.wait_for_timeout(25)
    raise AssertionError("the image of the current page was never asked")


def _release(held) -> None:
    for route in held:
        try:
            route.continue_()
        except Exception:  # noqa: BLE001 - the browser may have dropped the request since
            pass


def test_a_document_closed_while_its_page_loads_asks_no_thumbnail(page, ui):
    events = _record(page)
    held, gate = _hold_page_images(page)
    ui.open_bytes(page, "trois.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois.pdf", 3)
    _wait_held(page, held)
    page.get_by_role("toolbar", name="Barre d'outils").get_by_role(
        "button", name="Fermer le document", exact=True).click()
    expect(page.locator("#doc-name")).to_have_text("")
    gate["hold"] = False
    _release(held)
    page.wait_for_timeout(3500)  # past any fallback delay of the page
    asked = [u for k, u in events if k == "asked" and _is_thumb(u)]
    assert asked == [], [f"page {_page_no(u) + 1}" for u in asked]
    assert page.locator("#thumbnails .thumb").count() == 0


def test_a_document_replaced_while_its_page_loads_asks_thumbnails_of_the_new_one_only(page, ui):
    events = _record(page)
    held, gate = _hold_page_images(page)
    ui.open_bytes(page, "trois.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois.pdf", 3)
    _wait_held(page, held)
    gate["hold"] = False
    ui.open_bytes(page, "un.pdf", e01_pdfs.simple_pdf("Bonjour"))
    ui.wait_open(page, "un.pdf", 1)
    _release(held)
    _thumbs_all_shown(page)
    page.wait_for_timeout(3500)  # past any fallback delay of the page
    asked = [_page_no(u) for k, u in events if k == "asked" and _is_thumb(u)]
    assert asked == [0], f"thumbnails asked (page index): {asked}, expected those of un.pdf only"
    expect(page.locator("#thumbnails .thumb")).to_have_count(1)
