"""Step 48, t5 security, two tabs (two processes on one folder of the preferences, app/window.py
_Tabs): the style kept of « Texte » is not the one of the last case validated.

Defect: app/static/mentions.js, keepStyle(), skips the PUT /api/mentions/style when the style of
the case validated equals ``stored``, the style THIS page read at its launch or wrote itself. A
second tab that changed style_texte.json in the meantime is never seen: the first tab validates a
case in its style, nothing is written, and the file keeps the style of the other tab.

Expected (point 7 of the recipe, decision of the step: the style kept is the one of the first
word of the LAST case validated, kept from one launch to the next): after a case validated in
Helvetica 12 black, the next launch opens « Texte » in Helvetica 12 black.
Observed: the next launch opens « Texte » in Times 20 blue, the style of a case validated before
in the other tab.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs

ROOT = Path(__file__).resolve().parents[2]
ART = Path(os.environ.get("EDITEUR_PDF_E2E_RESULTATS", ROOT / "tmp"))
FORMAT = '#side [role=toolbar][aria-label="Mise en forme du texte"]'


class _Tab:
    def __init__(self, url: str, token: str):
        self.url, self.token = url, token
        self.page_url = f"{url}/#token={token}"


@pytest.fixture
def second_tab(_preferences_file):
    """The child of a second tab: its own process, the same folder of the preferences."""
    env = {**os.environ, "EDITEUR_PDF_PREFERENCES": str(_preferences_file)}
    env.pop("EDITOR_TEST_REAL_WINDOW", None)
    env.pop("EDITEUR_PDF_TEST_EXE", None)
    proc = subprocess.Popen([sys.executable, "-m", "app", "--serve", "0"], cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    killer = threading.Timer(60, proc.kill)
    killer.start()
    try:
        line = proc.stdout.readline().strip()
        killer.cancel()
        assert "/#token=" in line, f"the second server gave no address: {line!r}"
        url, token = line.split("/#token=")
        yield _Tab(url, token)
    finally:
        killer.cancel()
        proc.kill()
        proc.wait(10)


def _open(page, ui):
    ui.open_bytes(page, "style.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "style.pdf", 3)


def _click_page(page, fx=0.25, fy=0.3):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)


def _validate(page):
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".e03-text")).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")


def test_a_case_validated_last_in_another_tab_gives_its_style_to_the_next_launch(
        make_server, make_page, ui, _preferences_file, second_tab):
    store = _preferences_file.parent / "style_texte.json"
    first = make_page(make_server())
    second = make_page(second_tab)  # the two tabs are open before any style is kept
    assert not store.exists()

    # tab 1: a case in Times 20 blue, written to style_texte.json
    _open(first, ui)
    ui.command(first, "Texte").click()
    _click_page(first)
    first.get_by_label("Texte à ajouter").fill("Onglet un")
    first.get_by_label("Police").select_option(label="Times")
    first.get_by_label("Taille").fill("20")
    first.get_by_label("Couleur", exact=True).fill("#1e40af")
    _validate(first)
    for _ in range(50):
        if store.exists():
            break
        first.wait_for_timeout(100)
    assert json.loads(store.read_text(encoding="utf-8")) == {"font": "tiro", "size": 20.0, "color": "#1e40af"}

    # tab 2, afterwards: a case in Helvetica 12 black, the last case validated
    _open(second, ui)
    ui.command(second, "Texte").click()
    _click_page(second)
    expect(second.get_by_label("Police")).to_have_value("helv")
    expect(second.get_by_label("Taille")).to_have_value("12")
    second.get_by_label("Texte à ajouter").fill("Onglet deux")
    _validate(second)
    second.wait_for_timeout(1500)  # the PUT of the style, when there is one, goes out at « Valider »

    # the next launch: « Texte » opens in the style of the last case validated
    third = make_page(make_server())
    third.wait_for_function("window.EditorTexte && window.EditorTexte.choice")
    _open(third, ui)
    ui.command(third, "Texte").click()
    _click_page(third)
    try:
        expect(third.get_by_label("Police")).to_have_value("helv", timeout=3000)
        expect(third.get_by_label("Taille")).to_have_value("12", timeout=1000)
    finally:
        ART.mkdir(parents=True, exist_ok=True)
        third.locator(FORMAT).screenshot(path=str(ART / "style_autre_onglet_lancement_suivant.png"))
        (ART / "style_autre_onglet_fichier.json").write_text(
            store.read_text(encoding="utf-8") if store.exists() else "absent", encoding="utf-8")


def test_a_case_validated_after_a_reset_in_another_tab_keeps_its_style(
        make_server, make_page, ui, _preferences_file, second_tab):
    """Variant: tab 2 removes the style kept (« Réinitialiser le style »), then tab 1 validates a
    case in the style it had itself written: that case is the last one, its style is kept."""
    store = _preferences_file.parent / "style_texte.json"
    first = make_page(make_server())
    second = make_page(second_tab)
    assert not store.exists()

    # tab 1: a case in Times 20 blue, written to style_texte.json
    _open(first, ui)
    ui.command(first, "Texte").click()
    _click_page(first)
    first.get_by_label("Texte à ajouter").fill("Onglet un")
    first.get_by_label("Police").select_option(label="Times")
    first.get_by_label("Taille").fill("20")
    first.get_by_label("Couleur", exact=True).fill("#1e40af")
    _validate(first)
    for _ in range(50):
        if store.exists():
            break
        first.wait_for_timeout(100)
    assert json.loads(store.read_text(encoding="utf-8")) == {"font": "tiro", "size": 20.0, "color": "#1e40af"}

    # tab 2: « Réinitialiser le style », the file removed
    _open(second, ui)
    ui.open_task(second, "Ajouter")
    second.locator("#side").get_by_role("button", name="Réinitialiser le style", exact=True).click()
    expect(second.locator(".message.success").last).to_contain_text("Style du texte réinitialisé")
    assert not store.exists()

    # tab 1, afterwards: one more case, still in Times 20 blue, the last case validated
    ui.command(first, "Texte").click()
    _click_page(first, 0.5, 0.6)
    expect(first.get_by_label("Police")).to_have_value("tiro")
    expect(first.get_by_label("Taille")).to_have_value("20")
    first.get_by_label("Texte à ajouter").fill("Onglet un encore")
    _validate(first)
    for _ in range(50):
        if store.exists():
            break
        first.wait_for_timeout(100)
    try:
        assert store.exists(), "the style of the last case validated was not kept"
        assert json.loads(store.read_text(encoding="utf-8")) == {"font": "tiro", "size": 20.0, "color": "#1e40af"}
    finally:
        ART.mkdir(parents=True, exist_ok=True)
        (ART / "style_reinitialise_autre_onglet_fichier.json").write_text(
            store.read_text(encoding="utf-8") if store.exists() else "absent", encoding="utf-8")
