"""Step 99-ecrans, ergonomics pass: « Désinstaller » while a table is being searched or read."""

from __future__ import annotations

import threading
import time

from playwright.sync_api import expect

from app.engine import ia
from fixtures import e33_pdfs as F33
from options_fenetre import ouvrir, rubrique
from test_ia_ecrans import readers, scan, tool  # noqa: F401 (readers is a fixture)


def test_uninstalling_during_a_reading_is_not_told_as_an_installation(page, server, readers):  # noqa: F811
    """Défaut : « Désinstaller » pendant que PurePDF cherche ou lit un tableau répond « Une installation est déjà
    en cours. Attendez qu'elle finisse. », alors qu'aucune installation n'a lieu.
    Attendu (recette 7, texte vrai) : dire qu'une lecture est en cours."""
    readers.hold = threading.Event()
    F33.open_pdf(page, server, scan(ruled=False), "tarifs.pdf", 1)
    tool(page)
    end = time.monotonic() + 10
    while not ia.busy():
        assert time.monotonic() < end
        page.wait_for_timeout(20)
    ouvrir(page)
    rubrique(page, "Sécurité et mises à jour")
    assert ia.busy() and ia.state()["kind"] == "reperage"   # precondition: a search, no installation
    assert all(m["phase"] == "installe" for m in readers.status()["modes"].values())
    page.once("dialog", lambda d: d.accept())
    line = page.locator('#ia-card [data-mode="poussee"]')
    line.get_by_role("button", name="Désinstaller (Analyse poussée)").click()
    expect(line.get_by_role("alert")).to_be_visible()
    expect(line.get_by_role("alert")).not_to_contain_text("installation est déjà en cours")
    expect(line.get_by_role("alert")).to_contain_text("lecture")
