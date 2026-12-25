"""Step 57, point 4 (defects B11 of step 48 and B07 of step 58): a signature forgotten, or a style
forgotten, in one tab was still used by the other tabs.

Defects: signature_gardee.js read the kept signature once, at the launch of the page, and the
window « Signature » showed that copy at every opening (B11); mentions.js read the kept style of
« Texte » once, at the launch, and the other tab laid its next text in the style forgotten (B07).

Expected: after « Oublier cette signature » in one tab, the window « Signature » of another tab
proposes no signature; after « Réinitialiser le style » (the gesture of « Oublier le style » of
« Options ») in one tab, « Texte » of another tab lays its next text in Helvetica 12, black.

Path exercised: two tabs as the window makes them, two processes of the application on one
folder of the preferences (app/window.py, _Tabs), each tab launched once the signature or the
style was kept, so that it read them at its launch.
"""

from __future__ import annotations

import base64
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROOT = Path(__file__).resolve().parents[2]


class _Tab:
    def __init__(self, url: str, token: str):
        self.url, self.token = url, token
        self.page_url = f"{url}/#token={token}"


@pytest.fixture
def second_tab(_preferences_file):
    """The child of a second tab: its own process, the same folder of the preferences (as in
    tests/e2e/test_e48_style_d_un_autre_onglet_jamais_garde.py)."""
    env = {**os.environ, "EDITEUR_PDF_PREFERENCES": str(_preferences_file),
           "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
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
    ui.open_bytes(page, "onglets.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "onglets.pdf", 3)


def test_a_signature_forgotten_in_one_tab_is_not_proposed_in_another(
        make_server, make_page, ui, _preferences_file, second_tab):
    first = make_page(make_server())
    png = "data:image/png;base64," + base64.b64encode(e03_pdfs.png_alpha()).decode("ascii")
    kept = first.evaluate("(png) => Editor.api('/api/signature-gardee', {json: {kind: 'draw', width: 120,"
                          " height: 60, png}})", png)
    assert kept["signature"]["kind"] == "draw"
    second = make_page(second_tab)   # launched with the signature kept: it reads it now
    second.wait_for_function("window.EditorSignatureGardee")

    # tab 1: the window « Signature », « Oublier cette signature »
    first.reload()
    first.wait_for_function("window.Editor && Editor.ready")
    first.evaluate("Editor.ready")
    _open(first, ui)
    ui.command(first, "Signature").click()
    first.get_by_role("dialog", name="Signature").get_by_role("button", name="Oublier cette signature").click()
    expect(first.locator(".message.success").last).to_contain_text("Signature oubliée")

    # tab 2: its window proposes nothing
    _open(second, ui)
    dialog = ui.signature_tab(second, "Dessiner")
    expect(dialog.get_by_label("Garder cette signature pour les prochaines fois")).not_to_be_checked()
    expect(dialog.get_by_role("radio")).to_have_count(0)


def test_a_style_forgotten_in_one_tab_is_forgotten_by_texte_of_another(
        make_server, make_page, ui, _preferences_file, second_tab):
    store = _preferences_file.parent / "style_texte.json"
    first = make_page(make_server())
    first.evaluate("Editor.api('/api/mentions/style', {method: 'PUT', json: {font: 'tiro', size: 20,"
                   " color: '#1e40af'}})")
    assert store.exists()
    second = make_page(second_tab)   # launched with the style kept: « Texte » starts in Times 20
    second.wait_for_function("window.EditorTexte && window.EditorTexte.choice.font === 'tiro'")

    # tab 1: « Réinitialiser le style », the file removed
    _open(first, ui)
    ui.open_task(first, "Ajouter")
    first.locator("#side").get_by_role("button", name="Réinitialiser le style", exact=True).click()
    expect(first.locator(".message.success").last).to_contain_text("Style du texte réinitialisé")
    assert not store.exists()

    # tab 2: the next text of « Texte » is in Helvetica 12, black
    _open(second, ui)
    ui.command(second, "Texte").click()
    try:   # « Texte » armed reads the style kept again: a person clicks the page well after that answer
        second.wait_for_function("window.EditorTexte.choice.font === 'helv'", timeout=3000)
    except PlaywrightTimeout:
        pass   # the defect: the click below lays the case in the style forgotten, said by the assertions
    box = second.locator("#page-image").bounding_box()
    second.mouse.click(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.3)
    expect(second.get_by_label("Police")).to_have_value("helv")
    expect(second.get_by_label("Taille")).to_have_value("12")
    expect(second.get_by_label("Couleur", exact=True)).to_have_value("#000000")
