"""Step 31, point 5 (« depuis N s », N up to date every second): the count of the banner runs up
to two seconds behind the clock.

Defect: the banner is refreshed by one setInterval of 1 s started with the page, whatever the
time the late call left, and shows Math.floor of the time elapsed at the last tick. When the call
leaves just after a tick, every later tick falls 0.95 s after a whole second: the banner shows
« 5 s » at 5.95 s, « 6 s » until 7.95 s, and so on, nearly 2 s behind the clock (and it shows
up about 1 s after the 5 s of point 5). Measured by hand at 1440 px: « depuis 10 s » read
11.9 s after the call left.

Expected: the count follows the clock to the second: at any moment N is at most 1.5 s below the
time elapsed since the call left (a floor refreshed with the second of the call, or more often,
passes; a rounding also passes).

The phase of the 1 s tick is read without touching the code: a page image not loaded is checked
by the tick (core.js, oldestCall reads img.complete), so a probe image whose ``complete`` getter
records the time gives each tick. The call (Editor.refresh) is started 50 ms after a tick, as a
user's gesture can be. The block is the one of tests/e2e/test_e31_bandeau.py (``/api/e31/hold``).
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
# a probe image, out of any layout, whose « complete » is read by every check of the banner
_ARM = """() => {
  window.e31Ticks = [];
  window.e31Start = null;
  const img = document.createElement('img');
  img.setAttribute('src', '/api/document/page/0?e31probe=1');
  Object.defineProperty(img, 'complete', {get() {
    window.e31Ticks.push(Date.now());
    if (window.e31Start === null && window.e31Ticks.length === 2) {
      setTimeout(() => { window.e31Start = Date.now(); Editor.refresh().catch(() => {}); }, 50);
    }
    return true;
  }});
  img.style.cssText = 'position:fixed;left:-50px;top:-50px;width:1px;height:1px';
  document.body.appendChild(img);
}"""


class PreconditionError(Exception):
    pass


@pytest.fixture(scope="module")
def e31_routes(tmp_path_factory):
    folder = tmp_path_factory.mktemp("e31_routes_count")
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


def test_the_count_of_the_banner_follows_the_clock_to_the_second(e31_page):
    page = e31_page
    page.set_viewport_size({"width": 1440, "height": 860})
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 1)
    page.wait_for_timeout(1500)
    page.evaluate(_SEND, ["/api/e31/hold", {"seconds": 25}])
    page.wait_for_timeout(300)
    page.evaluate(_ARM)
    for _ in range(40):
        if page.evaluate("window.e31Start") is not None:
            break
        page.wait_for_timeout(100)
    if page.evaluate("window.e31Start") is None:
        raise PreconditionError(f"no tick of the banner seen: {page.evaluate('window.e31Ticks')}")
    expect(page.locator(BANNER)).to_be_visible(timeout=8000)

    samples = []
    for _ in range(30):
        samples.append(page.evaluate("""() => [(Date.now() - window.e31Start) / 1000,
          Number(document.getElementById('stuck-seconds').textContent),
          document.getElementById('stuck-banner').hidden]"""))
        page.wait_for_timeout(100)
    shown = [s for s in samples if not s[2]]
    if len(shown) < 20:
        raise PreconditionError(f"the banner did not stay shown: {samples}")
    worst = max(shown, key=lambda s: s[0] - s[1])
    assert worst[0] - worst[1] <= 1.5, (
        f"the banner says « depuis {worst[1]} s » {worst[0]:.2f} s after the call left "
        f"({worst[0] - worst[1]:.2f} s behind the clock); {len(shown)} readings")
