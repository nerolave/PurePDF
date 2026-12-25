"""Step 77 in Chromium: the update seen by the user (recette points 1, 2, 3, 4 and 8).

The page and its server are the real ones; the source of the update (``app.mise_a_jour.SOURCE``) is
aimed, in the process of the server, at a local HTTPS server of the test (certificate made by the
test, key of the signatures made by the test). No request leaves 127.0.0.1: GitHub is never read.
Every wait is on a state of the page or of the server, never a pause.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from options_fenetre import fermer, ouvrir

from app import __version__, mise_a_jour
from test_e77_outils import BASE_PATH, Server, installer_bytes, manifest, publish, source

NEXT = "99.1"


@pytest.fixture(autouse=True)
def _fresh_process(monkeypatch):
    monkeypatch.setattr(mise_a_jour, "PROCESS", mise_a_jour._Process())
    yield


@pytest.fixture
def github(tmp_path, monkeypatch):
    """The local HTTPS server that stands for GitHub, and the source of the update aimed at it."""
    running = Server(tmp_path / "tls")
    monkeypatch.setattr(mise_a_jour, "SOURCE", source(running))
    yield running
    running.close()


def wait_for(condition, timeout=15.0):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "the condition was not reached in time"
        time.sleep(0.05)


def reads(github):
    return [p for p in github.paths() if p == BASE_PATH + "latest.json"]


def about(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="À propos", exact=True).click()
    expect(page.locator("#about-current-version")).to_have_text(__version__)


def box(page):
    return page.locator("#e77-box")


def no_window_opened(page):
    assert page.dialogs == []
    assert page.locator("dialog[open]").count() == 0


def slow_installer(github, data, first=300_000):
    """The installer sent in two parts: the second waits for ``gate``."""
    gate = threading.Event()

    def send(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data[:first])
        handler.wfile.flush()
        gate.wait(20)
        try:
            handler.wfile.write(data[first:])
        except OSError:
            pass

    url = json.loads(manifest(github, NEXT, data))["download_url"]
    github.routes[url[len(github.url):]] = send
    return gate


def checked_now():
    """The automatic reading of today already made: only the gestures of the test read."""
    mise_a_jour.change_state(lambda s: s.__setitem__("last_auto", mise_a_jour.today()))


# ---- point 1 and 2 ----------------------------------------------------------------------------

def test_after_the_opening_one_reading_then_a_point_and_a_box_and_no_window(make_page, server, github):
    publish(github, NEXT, installer_bytes())
    page = make_page(server)
    # the reading comes after the opening, in the background
    wait_for(lambda: len(reads(github)) == 1)
    expect(page.locator("#btn-about")).to_have_class(re.compile(r"\be77-dot\b"))
    expect(page.locator("#btn-about")).to_have_attribute("aria-description", "Une mise à jour de PurePDF est disponible")
    no_window_opened(page)
    about(page)
    shown = box(page)
    expect(shown).to_be_visible()
    expect(shown.get_by_role("heading")).to_have_text(f"PurePDF {NEXT} est disponible")
    expect(shown).to_contain_text(f"Vous avez la version {__version__}.")
    expect(shown.locator("li")).to_have_text(["Copier un tableau entier vers Excel",
                                              "Ouverture plus rapide des gros fichiers"])
    for name in ("Mettre à jour", "Plus tard", "Ignorer cette version"):
        expect(shown.get_by_role("button", name=name, exact=True)).to_be_visible()
    # under the logo, which stays at the head of the view (step 76, defect B16)
    assert page.evaluate("document.getElementById('e77-box').previousElementSibling.classList.contains('about-logo')")
    no_window_opened(page)
    # a second opening the same day reads nothing
    second = make_page(server)
    expect(second.locator("#btn-about")).to_have_class(re.compile(r"\be77-dot\b"))
    second.wait_for_function("() => true")
    time_out = time.monotonic() + 6
    while time.monotonic() < time_out:
        assert len(reads(github)) == 1, "a second reading the same day"
        time.sleep(0.2)


def test_the_option_off_stops_the_automatic_reading(make_page, server, github):
    publish(github, NEXT, installer_bytes())
    checked_now()
    page = make_page(server)
    about(page)
    # the box sits in the section « Version » of « À propos », and the window « Options » shows the same setting (step 83)
    version = page.locator("section.about-sec").filter(has=page.get_by_role("heading", name="Version", exact=True))
    switch = version.get_by_role("checkbox", name="Rechercher les mises à jour chaque jour", exact=True)
    expect(switch).to_be_checked()
    other = ouvrir(page, "Sécurité et mises à jour").get_by_role("checkbox", name="Rechercher les mises à jour chaque jour", exact=True)
    expect(other).to_be_checked()
    other.uncheck()
    fermer(page)
    expect(switch).not_to_be_checked()   # the box in place follows
    switch.click()
    expect(switch).to_be_checked()
    wait_for(lambda: mise_a_jour.read_state().get("auto") is True)
    switch.click()
    expect(switch).not_to_be_checked()
    wait_for(lambda: mise_a_jour.read_state().get("auto") is False)
    # the next day, a new opening: no reading
    mise_a_jour.change_state(lambda s: s.__setitem__("last_auto", "2000-01-01"))
    again = make_page(server)
    with again.expect_response(lambda r: r.url.endswith("/api/mise-a-jour/auto"), timeout=15000):
        pass
    assert reads(github) == []
    expect(again.locator("#btn-about")).not_to_have_class(re.compile(r"\be77-dot\b"))
    # ticked again, it reads at the next opening
    mise_a_jour.set_auto(True)
    make_page(server)
    wait_for(lambda: len(reads(github)) == 1)


def test_without_network_nothing_is_shown(make_page, server, tmp_path, monkeypatch):
    import socket

    closed = socket.socket()
    closed.bind(("127.0.0.1", 0))
    port = closed.getsockname()[1]
    closed.close()
    monkeypatch.setattr(mise_a_jour, "SOURCE", mise_a_jour.Source(
        base_url=f"https://127.0.0.1:{port}/nerolave/PurePDF/main/",
        hosts={f"127.0.0.1:{port}": "/nerolave/PurePDF/"}, proxies={}, timeout=2.0))
    page = make_page(server)
    with page.expect_response(lambda r: r.url.endswith("/api/mise-a-jour/auto"), timeout=15000):
        pass
    wait_for(lambda: mise_a_jour.read_state().get("last_auto") == mise_a_jour.today()
             and not mise_a_jour.PROCESS.searching)
    page.evaluate("() => new Promise((r) => setTimeout(r, 800))")   # a poll of the page goes by
    expect(page.locator("#btn-about")).not_to_have_class(re.compile(r"\be77-dot\b"))
    about(page)
    expect(box(page)).to_be_hidden()
    no_window_opened(page)


def test_on_demand_the_search_says_up_to_date(make_page, server, github):
    publish(github, __version__, installer_bytes())
    checked_now()
    page = make_page(server)
    about(page)
    page.get_by_role("button", name="Rechercher une mise à jour", exact=True).click()
    expect(page.locator("#e77-search-said")).to_have_text(
        f"PurePDF est à jour : la version {__version__} est la dernière.")
    expect(box(page)).to_be_hidden()
    assert len(reads(github)) == 1


def test_later_and_ignore_take_the_box_and_the_point_away(make_page, server, github):
    publish(github, NEXT, installer_bytes())
    checked_now()
    mise_a_jour.check(mise_a_jour.SOURCE)
    page = make_page(server)
    expect(page.locator("#btn-about")).to_have_class(re.compile(r"\be77-dot\b"))
    about(page)
    box(page).get_by_role("button", name="Plus tard", exact=True).click()
    expect(box(page)).to_be_hidden()
    expect(page.locator("#btn-about")).not_to_have_class(re.compile(r"\be77-dot\b"))
    assert mise_a_jour.read_state()["later"] == mise_a_jour.today()
    # the next day it is back, and « Ignorer cette version » takes it away for good
    mise_a_jour.change_state(lambda s: s.__setitem__("later", "2000-01-01"))
    again = make_page(server)
    expect(again.locator("#btn-about")).to_have_class(re.compile(r"\be77-dot\b"))
    about(again)
    box(again).get_by_role("button", name="Ignorer cette version", exact=True).click()
    expect(box(again)).to_be_hidden()
    assert mise_a_jour.read_state()["ignored"] == NEXT
    third = make_page(server)
    third.wait_for_function("() => true")
    about(third)
    expect(box(third)).to_be_hidden()
    expect(third.locator("#btn-about")).not_to_have_class(re.compile(r"\be77-dot\b"))


# ---- point 3 and 4 --------------------------------------------------------------------------------

def test_the_download_shows_its_progress_then_the_two_ways_to_install(make_page, server, github):
    data = installer_bytes(3_000_000)
    publish(github, NEXT, data)
    gate = slow_installer(github, data)
    checked_now()
    mise_a_jour.check(mise_a_jour.SOURCE)
    page = make_page(server)
    about(page)
    box(page).get_by_role("button", name="Mettre à jour", exact=True).click()
    expect(box(page).get_by_role("heading")).to_have_text(f"Téléchargement de PurePDF {NEXT}")
    expect(box(page).locator("progress")).to_be_visible()
    expect(box(page).locator(".e77-amount")).to_have_text(re.compile(
        r"^\d+ Mo sur 3\. Vous pouvez continuer à travailler\.$"))
    expect(box(page).get_by_role("button", name="Annuler", exact=True)).to_be_visible()
    # the page stays usable meanwhile
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Pages", exact=True).click()
    about(page)
    expect(box(page).get_by_role("heading")).to_have_text(f"Téléchargement de PurePDF {NEXT}")
    gate.set()
    expect(box(page).get_by_role("heading")).to_have_text(f"PurePDF {NEXT} est prêt", timeout=20000)
    expect(box(page)).to_contain_text("L'installation prend quelques secondes. Vos documents ouverts seront rouverts ensuite.")
    expect(box(page).get_by_role("button", name="Installer à la fermeture", exact=True)).to_be_visible()
    expect(box(page).get_by_role("button", name="Installer maintenant", exact=True)).to_be_visible()
    installer = mise_a_jour.download_folder() / f"PurePDF-Setup_v{NEXT}.exe"
    assert installer.read_bytes() == data
    box(page).get_by_role("button", name="Installer à la fermeture", exact=True).click()
    expect(box(page)).to_contain_text(f"PurePDF {NEXT} s'installera à la fermeture de PurePDF.")
    assert mise_a_jour.read_state()["install"] == "fermeture"
    # the window, once closed, starts the installer silently
    started = []
    assert mise_a_jour.install_after_closing(mise_a_jour.SOURCE, launch=started.append)
    assert started == [[str(installer), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/MISEAJOUR=1"]]
    no_window_opened(page)


def test_cancel_stops_the_download(make_page, server, github):
    data = installer_bytes(3_000_000)
    publish(github, NEXT, data)
    gate = slow_installer(github, data)
    checked_now()
    mise_a_jour.check(mise_a_jour.SOURCE)
    page = make_page(server)
    about(page)
    box(page).get_by_role("button", name="Mettre à jour", exact=True).click()
    expect(box(page).locator(".e77-amount")).to_be_visible()
    box(page).get_by_role("button", name="Annuler", exact=True).click()
    gate.set()
    expect(box(page).get_by_role("heading")).to_have_text(f"PurePDF {NEXT} est disponible")
    wait_for(lambda: mise_a_jour.PROCESS.download is None)
    assert [p.name for p in mise_a_jour.download_folder().iterdir()] == []


def test_a_file_that_fails_its_check_is_said_and_nothing_is_ready(make_page, server, github):
    data = installer_bytes()
    bad = bytearray(data)
    bad[100] ^= 1
    publish(github, NEXT, data, served=bytes(bad))
    checked_now()
    mise_a_jour.check(mise_a_jour.SOURCE)
    page = make_page(server)
    about(page)
    box(page).get_by_role("button", name="Mettre à jour", exact=True).click()
    expect(box(page).get_by_role("alert")).to_have_text(
        "Le fichier téléchargé ne correspond pas à celui publié : il n'est pas installé, et votre version reste utilisable.")
    expect(box(page).get_by_role("button", name="Réessayer", exact=True)).to_be_visible()
    expect(box(page).get_by_role("button", name="Installer maintenant", exact=True)).to_have_count(0)
    assert [p.name for p in mise_a_jour.download_folder().iterdir()] == []
    assert "ready" not in mise_a_jour.read_state()
    assert not mise_a_jour.ask_install("fermeture")


def test_install_now_goes_through_the_usual_question_of_a_document_not_saved(make_page, server, github, ui,
                                                                             tmp_path):
    data = installer_bytes()
    publish(github, NEXT, data)
    checked_now()
    mise_a_jour.check(mise_a_jour.SOURCE)
    assert mise_a_jour.start_download(mise_a_jour.SOURCE)
    wait_for(lambda: mise_a_jour.PROCESS.download is None)
    page = make_page(server)
    doc = pymupdf.open()
    doc.new_page()
    doc.new_page()
    ui.open_bytes(page, "contrat.pdf", doc.tobytes())
    ui.wait_open(page, "contrat.pdf", 2)
    ui.click_command(page, "Tourner à droite")
    expect(page.locator("#doc-modified")).to_be_visible()
    about(page)
    box(page).get_by_role("button", name="Installer maintenant", exact=True).click()
    question = page.locator("#close-dialog")
    expect(question).to_be_visible()
    expect(page.locator("#close-text")).to_contain_text("a des modifications non enregistrées")
    assert mise_a_jour.read_state()["install"] == "maintenant"
    # « Annuler »: the window stays, the installation waits for the closing
    question.get_by_role("button", name="Annuler", exact=True).click()
    expect(question).to_be_hidden()
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(box(page)).to_contain_text(f"PurePDF {NEXT} s'installera à la fermeture de PurePDF.")
    box(page).get_by_role("button", name="Ne pas installer", exact=True).click()
    expect(box(page).get_by_role("button", name="Installer à la fermeture", exact=True)).to_be_visible()
    assert "install" not in mise_a_jour.read_state()


def test_the_documents_open_again_after_the_update(make_page, server, tmp_path):
    path = tmp_path / "rapport.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.save(path)
    mise_a_jour.write_state({"reopen": {"version": __version__, "paths": [str(path)]}})
    page = make_page(server)
    expect(page.locator("#doc-name")).to_have_text("rapport.pdf")
    assert "reopen" not in mise_a_jour.read_state()
    assert mise_a_jour.take_reopen() == [], "given once only"


def test_documents_kept_for_another_version_never_open_by_themselves(make_page, server, tmp_path):
    path = tmp_path / "rapport.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(path)
    # the installation did not happen: the version in place is not the one awaited
    mise_a_jour.write_state({"reopen": {"version": NEXT, "paths": [str(path)]}})
    page = make_page(server)
    wait_for(lambda: any(u.endswith("/api/mise-a-jour/rouvrir") for u in page.requests))
    page.wait_for_load_state("networkidle")
    expect(page.locator("#doc-name")).not_to_have_text("rapport.pdf")
    assert mise_a_jour.take_reopen() == []


def test_outside_the_installed_executable_the_view_says_the_update_is_absent(make_page, server, monkeypatch):
    """B06 of step 77: the Python kit, the Mac edition, a run from the repository (the source of
    production, not frozen): one sentence under the version, no search, no switch, no point."""
    import sys

    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(mise_a_jour, "SOURCE", mise_a_jour.PRODUCTION)
    page = make_page(server)
    about(page)
    version = page.locator("section.about-sec").filter(has=page.get_by_role("heading", name="Version", exact=True))
    expect(version.locator("#e77-absent")).to_have_text(
        "La mise à jour automatique n'existe que dans la version installée sur Windows et dans la version pour Mac.")
    expect(version.get_by_role("button", name="Rechercher une mise à jour")).to_have_count(0)
    expect(version.get_by_role("checkbox", name="Rechercher les mises à jour chaque jour")).to_have_count(0)
    expect(box(page)).to_be_hidden()
    expect(page.locator("#btn-about")).not_to_have_class(re.compile(r"\be77-dot\b"))
