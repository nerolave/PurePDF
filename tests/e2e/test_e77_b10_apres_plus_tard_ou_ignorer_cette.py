"""Step 77, ergonomics: after « Plus tard », the sentence of the search still points at a box gone.

« Rechercher une mise à jour » in « À propos » finds a newer version and writes, under the button,
« PurePDF X est disponible : voir l'encadré en haut de cette vue. » A click on « Plus tard » (or
« Ignorer cette version ») then hides the box and the point, but the sentence stays: the view says
to look at a box that is no longer there.
Expected: once the box is hidden, the sentence under the button no longer sends the user to it.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from app import __version__, mise_a_jour
from test_e77_outils import Server, installer_bytes, publish, source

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


@pytest.mark.parametrize("button", ["Plus tard", "Ignorer cette version"])
def test_the_sentence_of_the_search_never_points_at_a_box_gone(make_page, server, github, button):
    publish(github, NEXT, installer_bytes())
    mise_a_jour.change_state(lambda s: s.__setitem__("last_auto", mise_a_jour.today()))
    page = make_page(server)
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="À propos", exact=True).click()
    expect(page.locator("#about-current-version")).to_have_text(__version__)
    page.get_by_role("button", name="Rechercher une mise à jour", exact=True).click()
    said = page.locator("#e77-search-said")
    box = page.locator("#e77-box")
    # precondition: the search found the version and the box is shown
    expect(said).to_have_text(f"PurePDF {NEXT} est disponible : voir l'encadré en haut de cette vue.")
    expect(box).to_be_visible()
    box.get_by_role("button", name=button, exact=True).click()
    expect(box).to_be_hidden()
    expect(page.locator("#btn-about")).not_to_have_class(re.compile(r"\be77-dot\b"))
    expect(said).not_to_contain_text("voir l'encadré")
