"""Step 77, ergonomics: a click on « Annuler » during the download can be lost.

While the installer downloads, the page reads the state every 600 ms and rebuilds the whole box
(mise_a_jour.js, drawBox: ``box.replaceChildren()``), « Annuler » included. A click whose press
and release fall on each side of a rebuild lands on two different buttons: the browser fires no
click, and the download goes on without a word. Here the server keeps sending (about 640 Kio/s),
so the thread of the download sees a cancel at once: only the lost click can keep it going.
Expected (recette, point 3: the download « s'annule »): a press and a release on « Annuler », at
the same place, cancel the download.
"""

from __future__ import annotations

import json
import threading
import time

import pytest
from playwright.sync_api import expect

from app import __version__, mise_a_jour
from test_e77_outils import Server, installer_bytes, manifest, publish, source

NEXT = "99.1"


@pytest.fixture(autouse=True)
def _fresh_process(monkeypatch):
    monkeypatch.setattr(mise_a_jour, "PROCESS", mise_a_jour._Process())
    yield


@pytest.fixture
def github(tmp_path, monkeypatch):
    running = Server(tmp_path / "tls")
    monkeypatch.setattr(mise_a_jour, "SOURCE", source(running))
    yield running
    running.close()


def test_a_press_and_release_on_cancel_across_a_poll_cancel_the_download(make_page, server, github):
    data = installer_bytes(20_000_000)
    publish(github, NEXT, data)
    stop = threading.Event()

    def send(handler):   # a steady trickle: 32 Kio every 50 ms
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        for start in range(0, len(data), 32_768):
            if stop.is_set():
                return
            try:
                handler.wfile.write(data[start:start + 32_768])
                handler.wfile.flush()
            except OSError:
                return
            time.sleep(0.05)

    url = json.loads(manifest(github, NEXT, data))["download_url"]
    github.routes[url[len(github.url):]] = send
    mise_a_jour.change_state(lambda s: s.__setitem__("last_auto", mise_a_jour.today()))
    mise_a_jour.check(mise_a_jour.SOURCE)
    try:
        page = make_page(server)
        page.get_by_role("navigation", name="Tâches").get_by_role("button", name="À propos", exact=True).click()
        expect(page.locator("#about-current-version")).to_have_text(__version__)
        page.locator("#e77-box").get_by_role("button", name="Mettre à jour", exact=True).click()
        cancel = page.locator("#e77-box").get_by_role("button", name="Annuler", exact=True)
        expect(cancel).to_be_visible()
        # precondition: the download runs and moves
        expect(page.locator("#e77-box .e77-amount")).to_have_text(
            "1 Mo sur 20. Vous pouvez continuer à travailler.", timeout=10000)
        assert mise_a_jour.PROCESS.download is not None
        page.evaluate("window.__e77_pressed = document.getElementById('e77-progress').value")
        spot = cancel.bounding_box()
        page.mouse.move(spot["x"] + spot["width"] / 2, spot["y"] + spot["height"] / 2)
        page.mouse.down()
        # a poll of the page goes by while the button is held (a press lasts about 100 ms; the
        # page reads the state every 600 ms)
        # (tour 2: a poll is seen by the bar that moves, not by a new button, since the fix keeps
        # the button; before the fix both happen at every poll)
        page.wait_for_function("document.getElementById('e77-progress').value !== window.__e77_pressed",
                               timeout=5000)
        page.mouse.up()
        expect(page.locator("#e77-box h3")).to_have_text(f"PurePDF {NEXT} est disponible", timeout=5000)
    finally:
        stop.set()
