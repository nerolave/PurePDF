"""Step 31, point 5 (a banner at the top of the page area): the banner covers the pill of the tool.

Defect: with a tool chosen (here « Texte » of Ajouter), its pill (#tool-pill: the name of the
tool, what to do, « Quitter ») sits at the top centre of the page area. The banner of a document
that does not answer is drawn at the same place, above it (z-index 8 against 6): at 1440 px the
pill disappears entirely under it, « Quitter » included, as long as the banner shows. The user
who sees the document frozen loses the tool's own controls, which the banner was not meant to
hide.

Expected: the banner and the pill of the tool are both visible; a click at the centre of
« Quitter » of the pill reaches « Quitter » (the banner placed beside, under, or moving the pill).

The block is the one of tests/e2e/test_e31_bandeau.py: ``/api/e31/hold`` of the routes of the
tests (tests/test_e31_moteur.py) holds the document lock, then the user's call waits.
"""

from __future__ import annotations

import sys

import pymupdf
import pytest
from playwright.sync_api import expect

from conftest import command, open_bytes_in_page, wait_open
from test_e31_moteur import routes_package

BANNER = "#stuck-banner"
_SEND = """([path, body]) => {
  const token = new URLSearchParams(location.hash.slice(1)).get('token');
  fetch(path, {method: 'POST', headers: {'X-Editor-Token': token, 'Content-Type': 'application/json'},
               body: JSON.stringify(body)}).catch(() => {});
}"""
_HIT = """() => { const b = [...document.querySelectorAll('#tool-pill button')].find((x) =>
    x.getClientRects().length && x.textContent.includes('Quitter'));
  if (!b) return null;
  const r = b.getBoundingClientRect();
  const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return {reached: !!top && (top === b || b.contains(top)), top: top && (top.id || String(top.className))}; }"""


class PreconditionError(Exception):
    pass


@pytest.fixture(scope="module")
def e31_routes(tmp_path_factory):
    folder = tmp_path_factory.mktemp("e31_routes_pill")
    name = routes_package(folder)
    sys.path.insert(0, str(folder))
    yield (name,)
    sys.path.remove(str(folder))


@pytest.fixture
def e31_page(make_server, make_page, e31_routes):
    page = make_page(make_server(route_packages=e31_routes))
    yield page
    page.evaluate(_SEND, ["/api/e31/release", {}])


def _pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "page 1")
    return doc.tobytes()


def test_the_banner_leaves_the_pill_of_the_tool_visible(e31_page):
    page = e31_page
    page.set_viewport_size({"width": 1440, "height": 860})
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 1)
    command(page, "Texte").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    before = page.evaluate(_HIT)
    if not before or not before["reached"]:
        raise PreconditionError(f"« Quitter » of the pill is not reached before the block: {before}")

    page.evaluate(_SEND, ["/api/e31/hold", {"seconds": 25}])
    page.wait_for_timeout(300)
    page.evaluate("void Editor.refresh()")
    expect(page.locator(BANNER)).to_be_visible(timeout=8000)

    during = page.evaluate(_HIT)
    assert during and during["reached"], (
        f"the banner covers the pill of the tool: the centre of « Quitter » hits {during}")
