"""What the human asked after trying 1.45 (2026-12-23): the lighter and the protected copies in the
menu « Enregistrer », « Suggérez une amélioration » always in sight, the address of the mail boxed."""

from __future__ import annotations

import os

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e86_partager as share
from fixtures import e02_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e86_partager import hands, saved  # noqa: F401 - hands is autouse

SHOTS = os.environ.get("EDITOR_SHOTS")
SECRET = "Mot de passe 146!"


def _shot(page, name):
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + ".png"))


def _picture() -> bytes:
    with pymupdf.open() as doc:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 1800, 1200), False)
        for x in range(0, 1800, 6):
            pix.set_rect(pymupdf.IRect(x, 0, x + 6, 1200), (x % 255, (x * 7) % 255, 90))
        doc.new_page().insert_image(pymupdf.Rect(60, 60, 360, 260), pixmap=pix)
        doc[0].insert_text((60, 300), "photo du contrat")
        return doc.tobytes()


def _choose(page, item):
    page.locator("#btn-save-menu").click()
    page.locator(item).click()


def test_the_lighter_copy_is_written_where_chosen(page, tmp_path):
    path = tmp_path / "Photo.pdf"
    path.write_bytes(_picture())
    page.evaluate("p => Editor._openPath(p)", str(path))
    expect(page.locator("#doc-name")).to_have_text(path.name)
    page.locator("#btn-save-menu").click()
    names = page.locator("#save-menu").get_by_role("menuitem").evaluate_all("(a) => a.map((b) => b.childNodes[1].data)")
    assert names == ["Enregistrer", "Enregistrer sous…", "Enregistrer une copie allégée…", "Enregistrer une copie protégée…",
                     "Enregistrer une copie biffée…", "Retour à l'original…"]
    _shot(page, "menu-enregistrer")
    page.locator("#btn-save-light").click()
    expect(page.get_by_label("Chemin du fichier")).to_have_value("Photo (allégé).pdf")
    out = tmp_path / "copie.pdf"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Copie allégée enregistrée (")
    before = path.read_bytes()
    assert out.stat().st_size < len(before) and path.read_bytes() == before
    with pymupdf.open(out) as doc:
        assert "photo du contrat" in doc[0].get_text()
    expect(page.locator("#doc-name")).to_have_text(path.name)  # the document open stays the same
    # the same name again: asked first
    page.once("dialog", lambda d: d.dismiss())
    _choose(page, "#btn-save-light")
    kept = out.stat().st_mtime_ns
    f.answer_path(page, out)
    page.wait_for_timeout(800)
    assert out.stat().st_mtime_ns == kept
    # never over the document itself
    _choose(page, "#btn-save-light")
    f.answer_path(page, path)
    f.wait_message(page, "error", "Ce fichier est celui du document ouvert")
    assert path.read_bytes() == before


def test_the_protected_copy_asks_its_password_twice(page, saved, tmp_path):  # noqa: F811
    _choose(page, "#btn-save-locked")
    box = page.get_by_role("dialog", name="Copie protégée par un mot de passe")
    expect(box).to_be_visible()
    _shot(page, "copie-protegee")
    go = box.get_by_role("button", name="Choisir le dossier")
    go.click()
    expect(box.get_by_role("alert")).to_contain_text("de 1 à 40 caractères")
    box.get_by_label("Mot de passe de la copie").fill(SECRET)
    box.get_by_label("Confirmation").fill("autre")
    go.click()
    expect(box.get_by_role("alert")).to_have_text("Les deux saisies du mot de passe diffèrent.")
    box.get_by_label("Confirmation").fill(SECRET)
    go.click()
    expect(page.get_by_label("Chemin du fichier")).to_have_value("Contrat & fils été (protégé).pdf")
    out = tmp_path / "secret.pdf"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Copie protégée enregistrée")
    with pymupdf.open(out) as doc:
        assert doc.needs_pass and not doc.authenticate("autre") and doc.authenticate(SECRET)
        assert doc.page_count == 4
    assert page.locator("#copy-password").input_value() == ""
    with pymupdf.open(saved) as doc:
        assert not doc.needs_pass
    # given up: nothing asked, nothing written
    _choose(page, "#btn-save-locked")
    box.get_by_role("button", name="Annuler").click()
    expect(box).to_be_hidden()
    expect(page.get_by_label("Chemin du fichier")).to_be_hidden()


def test_the_entries_wait_for_a_document(page):
    expect(page.locator("#btn-save-light")).to_be_disabled()
    expect(page.locator("#btn-save-locked")).to_be_disabled()


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_suggestion_is_always_in_sight_and_its_address_boxed(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
    rail = page.locator("#e80-rail")
    expect(rail).to_be_visible()
    expect(rail).to_have_accessible_name("Suggérez une amélioration")
    assert rail.evaluate("(b) => b.nextElementSibling.id") == "btn-about"
    page.locator("#btn-about").click()
    wide = page.locator("#e80-open")
    expect(wide).to_have_text("Suggérez une amélioration")
    _shot(page, "a-propos-" + theme)
    rail.click()
    box = page.get_by_role("dialog", name="Suggérez une amélioration")
    expect(box.locator("#e80-to")).to_contain_text("Destinataire")
    expect(box.locator("#e80-address")).to_have_text("purepdf.contact@gmail.com")
    page.evaluate("navigator.clipboard.writeText = async (t) => { window.copied = t; }")
    box.get_by_role("button", name="Copier l'adresse").click()
    expect(box.locator("#e80-said")).to_have_text("Adresse copiée\u00a0: purepdf.contact@gmail.com.")
    assert page.evaluate("window.copied") == "purepdf.contact@gmail.com"
    _shot(page, "suggestion-" + theme)
    page.keyboard.press("Escape")
    expect(box).to_be_hidden()
    expect(rail).to_be_focused()


@pytest.mark.parametrize("size", [(1280, 620), (640, 480)])
def test_the_bar_still_reaches_the_options_in_a_low_window(page, saved, size):  # noqa: F811
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.locator("#btn-options").scroll_into_view_if_needed()
    expect(page.locator("#btn-options")).to_be_in_viewport()
    page.locator("#e80-rail").scroll_into_view_if_needed()
    expect(page.locator("#e80-rail")).to_be_in_viewport()
    _shot(page, f"barre-{size[0]}x{size[1]}")
