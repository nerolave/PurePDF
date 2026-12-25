"""Step 31, points 5, 6, 8 and 9 in a browser: the banner of a document that does not answer.

The server runs in this process with the routes of the tests of step 31 (``ROUTES`` of
tests/test_e31_moteur.py): ``/api/e31/hold`` holds the document lock, as a long computation
does, until ``/api/e31/release``. The hold is sent by a plain ``fetch`` of the page, not by
``Editor.api``, so that the late call watched is the one of the user (``Editor.refresh``, a
page image). In a browser the page has no native API: the banner offers « Attendre » only
and says to start the editor again (point 9); « Fermer de force » is proved in the real window
(tests/e2e/test_e31_fermer_de_force.py).
"""

from __future__ import annotations

import sys

import pymupdf
import pytest
from playwright.sync_api import expect

from conftest import open_bytes_in_page, wait_open
from test_e31_moteur import Precondition, routes_package

BANNER = "#stuck-banner"


@pytest.fixture(scope="module")
def e31_routes(tmp_path_factory):
    folder = tmp_path_factory.mktemp("e31_routes")
    name = routes_package(folder)
    sys.path.insert(0, str(folder))
    yield (name,)
    sys.path.remove(str(folder))


@pytest.fixture
def e31_page(make_server, make_page, e31_routes):
    page = make_page(make_server(route_packages=e31_routes))
    yield page
    page.evaluate(_SEND, ["/api/e31/release", {}])


_SEND = """([path, body]) => {
  const token = new URLSearchParams(location.hash.slice(1)).get('token');
  fetch(path, {method: 'POST', headers: {'X-Editor-Token': token, 'Content-Type': 'application/json'},
               body: JSON.stringify(body)}).catch(() => {});
}"""


def _pdf(pages: int = 2) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    return doc.tobytes()


def _hold(page, seconds: float = 60) -> None:
    page.evaluate(_SEND, ["/api/e31/hold", {"seconds": seconds}])
    page.wait_for_timeout(300)


def _release(page) -> None:
    page.evaluate(_SEND, ["/api/e31/release", {}])


def _seconds(page) -> int:
    return int(page.locator("#stuck-seconds").text_content())


def test_a_late_call_shows_the_banner_wait_hides_it_ten_seconds_then_it_leaves(e31_page):
    page = e31_page
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}).then(() => Editor.refresh())")
    expect(page.locator("#doc-modified")).to_be_visible()
    banner = page.locator(BANNER)
    expect(banner).to_be_hidden()
    page.get_by_role("button", name="Ouvrir", exact=True).focus()
    focused = page.evaluate("document.activeElement && document.activeElement.id")

    _hold(page)
    page.evaluate("void Editor.refresh()")
    page.wait_for_timeout(3500)
    expect(banner).to_be_hidden()  # not before 5 s
    expect(banner).to_be_visible(timeout=4000)
    assert banner.get_attribute("role") == "alert"
    assert page.locator("#stuck-seconds").get_attribute("aria-live") == "off"
    expect(banner.locator("#stuck-late")).to_have_text("Le document ne répond plus depuis %d s." % _seconds(page))
    first = _seconds(page)
    assert first >= 5
    page.wait_for_timeout(2200)
    assert _seconds(page) >= first + 2  # the count follows every second
    expect(banner.get_by_text("Les modifications non enregistrées seront perdues.", exact=True)).to_be_visible()
    # point 9: no native API in a browser, « Attendre » only and the sentence to start again
    expect(banner.get_by_role("button", name="Attendre", exact=True)).to_be_visible()
    expect(banner.get_by_role("button", name="Fermer de force", exact=True)).to_be_hidden()
    expect(banner.get_by_role("button", name="Relancer", exact=True)).to_be_hidden()
    expect(banner.get_by_text("Pour fermer ce document, fermez PurePDF puis relancez-le.", exact=True)).to_be_visible()
    # the banner never takes the focus
    assert page.evaluate("document.activeElement && document.activeElement.id") == focused

    banner.get_by_role("button", name="Attendre", exact=True).click()
    expect(banner).to_be_hidden()
    page.wait_for_timeout(8000)
    expect(banner).to_be_hidden()  # hidden 10 s more
    expect(banner).to_be_visible(timeout=4000)  # the call is still without a reply
    _release(page)
    expect(banner).to_be_hidden(timeout=4000)  # it answered: the banner leaves by itself


def test_a_page_image_not_loaded_counts_as_a_late_call(e31_page):
    page = e31_page
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    page.wait_for_timeout(500)
    _hold(page)
    page.evaluate("""() => { const i = new Image(); i.id = 'e31-probe'; i.width = 50; i.height = 50;
      document.body.prepend(i); i.src = Editor.imageUrl(1, 0.5); }""")
    assert page.evaluate("Editor.state.doc !== null")
    expect(page.locator(BANNER)).to_be_visible(timeout=8000)
    _release(page)
    expect(page.locator(BANNER)).to_be_hidden(timeout=4000)


def test_lazy_thumbnails_out_of_view_are_no_late_call(e31_page):
    page = e31_page
    open_bytes_in_page(page, "long.pdf", _pdf(80))
    wait_open(page, "long.pdf", 80)
    page.wait_for_timeout(2000)
    # precondition: thumbnails out of view are never asked, so they stay not complete
    waiting = page.evaluate("""[...document.querySelectorAll('img')].filter((i) =>
      (i.getAttribute('src') || '').startsWith('/api/document/page/') && !i.complete).length""")
    if not waiting > 0:
        raise Precondition("every page image is already loaded")
    page.wait_for_timeout(5500)
    expect(page.locator(BANNER)).to_be_hidden()


def test_a_call_refused_by_the_network_shows_the_stopped_banner(e31_page):
    page = e31_page
    # a call of the start answered after the refusal says the engine is there, and hides the banner
    page.wait_for_load_state("networkidle")
    page.route("**/api/document", lambda route: route.abort())
    page.evaluate("Editor.refresh().catch(() => {})")
    banner = page.locator(BANNER)
    expect(banner).to_be_visible(timeout=3000)
    expect(banner.locator("#stuck-stopped")).to_have_text(
        "Le document ne répond plus\u00a0: son traitement s'est arrêté.")
    expect(banner.locator("#stuck-late")).to_be_hidden()
    expect(banner.get_by_role("button", name="Attendre", exact=True)).to_be_hidden()
    expect(banner.get_by_role("button", name="Relancer", exact=True)).to_be_hidden()  # no native API
    expect(banner.get_by_text("Pour fermer ce document, fermez PurePDF puis relancez-le.", exact=True)).to_be_visible()
    page.unroute("**/api/document")
    page.evaluate("Editor.refresh()")
    expect(banner).to_be_hidden(timeout=3000)  # a reply again: the engine is there


_CONTRAST = """() => {
  const rgb = (c) => c.match(/[\\d.]+/g).slice(0, 3).map(Number);
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const back = rgb(getComputedStyle(document.getElementById('stuck-banner')).backgroundColor);
  return ['stuck-late', 'stuck-loss', 'stuck-browser'].map((id) =>
    ratio(rgb(getComputedStyle(document.getElementById(id)).color), back));
}"""


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_banner_is_readable_and_reached_by_the_keyboard(e31_page, theme):
    page = e31_page
    page.evaluate("(t) => { document.documentElement.dataset.theme = t; }", theme)
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}).then(() => Editor.refresh())")
    expect(page.locator("#doc-modified")).to_be_visible()
    _hold(page)
    page.evaluate("void Editor.refresh()")
    expect(page.locator(BANNER)).to_be_visible(timeout=8000)
    assert page.evaluate("getComputedStyle(document.getElementById('stuck-banner')).backgroundColor") \
        not in ("rgba(0, 0, 0, 0)", "transparent")
    ratios = page.evaluate(_CONTRAST)
    assert min(ratios) >= 4.5, ratios
    page.locator("#viewer").focus()
    page.keyboard.press("Shift+Tab")
    for _ in range(80):
        if page.evaluate("document.activeElement.id") == "stuck-wait":
            break
        page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "stuck-wait"


def test_the_page_of_a_new_engine_says_the_document_was_closed_by_force(make_server, make_page):
    server = make_server()
    page = make_page(server, wait_ready=False)
    page.goto(server.page_url + "&forced=1")
    page.reload()  # a new fragment alone does not load the page again
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    expect(page.locator("#messages .message.warning").last).to_have_text("Le document a été fermé de force.")
    assert "forced" not in page.evaluate("location.hash")
    expect(page.get_by_role("button", name="Ouvrir un PDF")).to_be_visible()
