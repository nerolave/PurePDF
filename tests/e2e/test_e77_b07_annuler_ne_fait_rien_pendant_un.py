"""Step 77, ergonomics: « Annuler » does nothing while the download is stalled, then says GitHub failed.

The thread of the download (app/mise_a_jour.py, ``download``) looks at the cancel only between two
reads of 256 Kio; a read waits up to DOWNLOAD_TIMEOUT (30 s) when the server sends nothing more.
Seen: after a click on « Annuler » the box keeps « Téléchargement de PurePDF … » and its « Annuler »
for about 29 s, then shows « La mise à jour … n'a pas abouti », « Le téléchargement s'est
interrompu : GitHub ne répond plus. », « Réessayer »: the cancel asked is lost.
Expected (recette, point 3, the download « s'annule »): within a few seconds of the click the box is
back to « PurePDF X est disponible », with no error.
"""

from __future__ import annotations

import json
import threading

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


def test_cancel_of_a_stalled_download_is_done_at_once_and_says_no_error(make_page, server, github):
    data = installer_bytes(3_000_000)
    publish(github, NEXT, data)
    gate = threading.Event()
    sent = threading.Event()

    def send(handler):   # a part of the file, then nothing more: the network stalls
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data[:300_000])
        handler.wfile.flush()
        sent.set()
        gate.wait(60)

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
        # precondition: the server sent its part and the download runs
        assert sent.wait(10)
        assert mise_a_jour.PROCESS.download is not None
        cancel.click()
        expect(page.locator("#e77-box h3")).to_have_text(f"PurePDF {NEXT} est disponible", timeout=5000)
        expect(page.locator("#e77-box [role=alert]")).to_have_count(0)
    finally:
        gate.set()
