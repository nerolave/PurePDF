"""Step 31, point 5 (the banner is reached by the keyboard): « Attendre » pressed by the keyboard
drops the focus on <body>.

Defect: a user who sees the document frozen reaches « Attendre » by Tab and presses Entrée.
The banner hides (point 6) with the focused button inside it, and nothing takes the focus:
``document.activeElement`` is <body>. A screen reader says nothing of where the user is, and
the next Tab starts again from the page.

Expected: after « Attendre » by the keyboard, the focus is on a visible element of the page (the
one that had it before the banner, or the page area), never <body>.

The block is the one of tests/e2e/test_e31_bandeau.py: ``/api/e31/hold`` of the routes of the
tests (tests/test_e31_moteur.py) holds the document lock, then the user's call waits.
"""

from __future__ import annotations

import sys

import pymupdf
import pytest
from playwright.sync_api import expect

from conftest import open_bytes_in_page, wait_open
from test_e31_moteur import routes_package

BANNER = "#stuck-banner"
_SEND = """([path, body]) => {
  const token = new URLSearchParams(location.hash.slice(1)).get('token');
  fetch(path, {method: 'POST', headers: {'X-Editor-Token': token, 'Content-Type': 'application/json'},
               body: JSON.stringify(body)}).catch(() => {});
}"""


class PreconditionError(Exception):
    pass


@pytest.fixture(scope="module")
def e31_routes(tmp_path_factory):
    folder = tmp_path_factory.mktemp("e31_routes_focus")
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
    for i in range(2):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    return doc.tobytes()


def test_attendre_by_the_keyboard_keeps_the_focus_on_the_page(e31_page):
    page = e31_page
    page.set_viewport_size({"width": 1440, "height": 860})
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    page.evaluate(_SEND, ["/api/e31/hold", {"seconds": 25}])
    page.wait_for_timeout(300)
    page.evaluate("void Editor.refresh()")
    expect(page.locator(BANNER)).to_be_visible(timeout=8000)

    # the keyboard only: from the page area, Shift+Tab reaches « Attendre »
    page.locator("#viewer").focus()
    for _ in range(40):
        page.keyboard.press("Shift+Tab")
        if page.evaluate("document.activeElement.id") == "stuck-wait":
            break
    if page.evaluate("document.activeElement.id") != "stuck-wait":
        raise PreconditionError("« Attendre » was not reached by Shift+Tab")

    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    if not page.evaluate("document.getElementById('stuck-banner').hidden"):
        raise PreconditionError("« Attendre » did not hide the banner")

    active = page.evaluate("""() => { const a = document.activeElement;
      return {tag: a.tagName, id: a.id, shown: !!a.getClientRects().length}; }""")
    assert active["tag"] != "BODY" and active["shown"], (
        f"after « Attendre » by the keyboard the focus is lost: activeElement is {active}")
