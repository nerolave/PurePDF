"""Step 33, B27: the calls of the selection in the background give way to the calls of the human.

A browser opens six connections at most to the server; a seventh call waits in the browser until
one of them ends. The text layers of the pages shown (GET /api/selection/page/<n>), their tables
and the OCR of the scans are asked without a gesture: all at once, they took the connections the
calls of the human need, and while the document was held by a long computation a call of the
human never even left the browser (tests/e2e/test_e31_bandeau.py fell 2 times in 8: the release
of the hold waited behind two layers, two page images and the document). The background calls
keep to two connections at most, one for the layers and the tables, one for the OCR.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e33_pdfs as F

PAGES = 8
MOST = 2


def _flat_pages() -> bytes:
    """Pages wide and low, so that many are shown at once, each with a line of text."""
    doc = pymupdf.open()
    for i in range(PAGES):
        doc.new_page(width=595, height=110).insert_text((40, 60), f"ligne de la page {i + 1}", fontsize=14)
    return doc.tobytes()


def test_the_background_calls_of_the_selection_take_two_connections_at_most(make_page, server):
    page = make_page(server)
    page.set_viewport_size({"width": 1280, "height": 1000})
    flight = set()
    most = [0]
    started = []

    def begin(r):
        if "/api/selection/" in r.url:
            flight.add(id(r))
            started.append(r.url.split("?")[0].rsplit("/api/", 1)[-1])
            most[0] = max(most[0], len(flight))

    def end(r):
        flight.discard(id(r))

    page.on("request", begin)
    page.on("requestfinished", end)
    page.on("requestfailed", end)
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "plat.pdf", "mimeType": "application/pdf", "buffer": _flat_pages()}])
    expect(page.locator("#doc-name")).to_have_text("plat.pdf")
    shown = page.evaluate("""() => [...document.querySelectorAll('.page-slot')].filter((s) => {
        const r = s.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; }).length""")
    if shown < 4:
        raise RuntimeError(f"precondition: 4 pages shown at least, {shown} are")
    for n in range(4):
        expect(F.words(page, n)).not_to_have_count(0, timeout=20000)
    page.wait_for_timeout(1500)  # the tables of the pages with a layer, after their rest
    layers = sorted({u for u in started if u.startswith("selection/page/")})
    if len(layers) < 4:
        raise RuntimeError(f"precondition: the layers of 4 pages asked at least, asked: {started}")
    assert most[0] <= MOST, (f"{most[0]} calls of the selection in flight at once, {MOST} at most "
                             f"leave the other connections to the human; asked: {started}")


def _many_pages(count: int = 30) -> bytes:
    doc = pymupdf.open()
    for i in range(count):
        doc.new_page(width=595, height=300).insert_text((40, 60), f"ligne de la page {i + 1}", fontsize=14)
    return doc.tobytes()


def test_a_background_call_waits_for_the_reply_of_a_call_of_the_human(make_page, server):
    page = make_page(server)
    page.set_viewport_size({"width": 1280, "height": 800})
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "long.pdf", "mimeType": "application/pdf", "buffer": _many_pages()}])
    expect(page.locator("#doc-name")).to_have_text("long.pdf")
    expect(F.words(page, 0)).not_to_have_count(0, timeout=20000)
    page.wait_for_timeout(1500)  # the tables of the pages shown, after their rest
    last = 29
    if page.locator(f'.page-slot[data-page="{last}"] > .sel-layer').count():
        raise RuntimeError("precondition: the layer of the last page is asked only once it is shown")
    held = []
    page.route("**/api/document", lambda route: held.append(route))
    page.evaluate("() => { window.__b27 = Editor.api('/api/document').then(() => 'answered'); }")
    page.wait_for_timeout(300)
    if not held:
        raise RuntimeError("precondition: the call of the human is not held")
    issued = []
    page.on("request", lambda r: issued.append(r.url.split("?")[0].rsplit("/api/", 1)[-1])
            if "/api/selection/" in r.url else None)
    # the human scrolls to the end while the call waits: the images of the last pages load
    page.locator("#viewer").evaluate("(v) => { v.scrollTop = v.scrollHeight; }")
    page.wait_for_function(
        """n => { const img = document.querySelector('.page-slot[data-page="' + n + '"] img');
                  return img && img.complete && img.naturalWidth; }""", arg=last, timeout=20000)
    page.wait_for_timeout(1500)
    during = list(issued)
    held[0].continue_()
    page.unroute("**/api/document")
    assert page.evaluate("window.__b27") == "answered"
    expect(F.words(page, last)).not_to_have_count(0, timeout=20000)
    assert not during, f"calls of the selection left while a call of the human waited for its reply: {during}"
