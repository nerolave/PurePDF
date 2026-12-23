"""Step 80: the window « Envoyer une remarque » in Chromium (recipe points 1 to 6).

The browser and the mail program are never opened: ``liens._open_external`` is replaced in the
process of the server. The clipboard of Windows is shared by the whole PC: ``writeText`` is
replaced in the page by a record.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import pymupdf
import pytest
from playwright.sync_api import expect

from app import __version__
from app.engine import liens
from conftest import open_bytes_in_page, wait_open


@pytest.fixture
def opened(monkeypatch):
    seen = []
    monkeypatch.setattr(liens, "_open_external", seen.append)
    return seen


@pytest.fixture
def shown(page, opened):
    page.evaluate("""() => { window.copied = [];
      navigator.clipboard.writeText = async (t) => {
        if (window.clipboardBusy) throw new DOMException('busy', 'NotAllowedError'); window.copied.push(t); }; }""")
    show(page)
    return page


def show(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="À propos", exact=True).click()
    page.get_by_role("button", name="Envoyer une remarque", exact=True).click()
    expect(dialog(page)).to_be_visible()


def dialog(page):
    return page.get_by_role("dialog", name="Envoyer une remarque")


def press(page, name):
    dialog(page).get_by_role("button", name=name, exact=True).click()


def fill(page, title="Le bouton ne répond pas", text="Quand je clique, rien."):
    dialog(page).get_by_role("textbox", name="Titre").fill(title)
    dialog(page).get_by_role("textbox", name="Description").fill(text)


def said(page):
    return page.locator("#e80-said")


def test_the_window_opens_without_document_on_its_title(shown):
    page = shown
    expect(page.locator("#e80-name")).to_be_focused()
    expect(dialog(page).get_by_role("radio", name="Problème")).to_be_checked()
    expect(dialog(page)).to_contain_text("Sur GitHub, la remarque est publique et demande un compte.")
    expect(dialog(page).get_by_role("checkbox", name=re.compile("^Joindre"))).to_be_checked()
    expect(dialog(page)).to_contain_text(re.compile(
        rf"Joindre PurePDF {re.escape(__version__)}, .+, kit Python, affichage 100\u00a0%"))
    page.keyboard.press("Escape")
    expect(dialog(page)).to_be_hidden()
    expect(page.locator("#e80-open")).to_be_focused()


@pytest.mark.parametrize("name,to", [("Par mail", "mailto:purepdf.contact@gmail.com"),
                                     ("Sur GitHub", "https://github.com/nerolave/PurePDF/issues/new")])
def test_the_remark_opens_already_written(shown, opened, name, to):
    page = shown
    dialog(page).get_by_role("radio", name="Idée").check()
    fill(page)
    press(page, name)
    expect(said(page)).to_contain_text("relisez-le")
    (uri,) = opened
    assert uri.split("?")[0] == to
    fields = [value for _, value in parse_qsl(urlsplit(uri).query)]
    assert fields[0].endswith("Idée\u00a0: Le bouton ne répond pas")
    assert fields[1].startswith("Quand je clique, rien.") and __version__ in fields[1]
    # the page itself asked nothing outside this PC
    assert all(r.startswith((page.url.split("/#")[0], "data:", "blob:")) for r in page.requests)


def test_each_fact_can_be_left_out_and_the_line_says_what_goes(shown):
    page = shown
    fill(page)
    line = page.locator("#e80-join")
    choose = dialog(page).get_by_role("button", name="Choisir les informations jointes")
    choose.click()
    expect(choose).to_have_attribute("aria-expanded", "true")
    page.locator('#e80-facts input[data-key="systeme"]').uncheck()
    expect(page.locator('#e80-facts input[data-key="systeme"]')).to_be_focused()
    expect(line).not_to_contain_text("Windows")
    press(page, "Copier")
    expect(said(page)).to_contain_text("Remarque copiée")
    assert page.evaluate("copied.at(-1)").split("\n")[-1] == f"PurePDF {__version__}, kit Python, affichage 100\u00a0%"
    page.locator("#e80-all").uncheck()
    expect(page.locator("#e80-facts input:checked")).to_have_count(0)
    press(page, "Copier")
    page.wait_for_function("copied.length === 2")
    assert page.evaluate("copied.at(-1)") == "Problème\u00a0: Le bouton ne répond pas\n\nQuand je clique, rien."
    page.locator("#e80-all").check()
    expect(page.locator("#e80-facts input:checked")).to_have_count(4)


def test_nothing_of_the_open_document_enters_the_remark(shown, opened):
    page = shown
    page.keyboard.press("Escape")
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), "ContenuSecret")
        doc.set_metadata({"title": "TitreSecret"})
        open_bytes_in_page(page, "NomSecret.pdf", doc.tobytes())
    wait_open(page, "NomSecret.pdf", 1)
    show(page)   # the opening ended the view « À propos »
    fill(page)
    press(page, "Par mail")
    expect(said(page)).to_contain_text("messagerie")
    press(page, "Copier")
    expect(said(page)).to_contain_text("copiée")
    assert "Secret" not in opened[0] + page.evaluate("copied.at(-1)") + dialog(page).inner_text()


def test_too_long_is_said_and_copy_stays_possible(shown, opened):
    page = shown
    long = "La fenêtre se ferme. " * 400
    fill(page, text=long)
    for name, place in (("Par mail", "votre messagerie"), ("Sur GitHub", "GitHub")):
        press(page, name)
        expect(said(page)).to_contain_text(re.compile(
            f"trop longue pour s'ouvrir dans {place}. Raccourcissez-la d'environ .+ caractères, ou utilisez « Copier »"))
    assert opened == []
    assert page.locator("#e80-text").input_value() == long
    press(page, "Copier")
    expect(said(page)).to_contain_text("copiée")
    assert long.strip() in page.evaluate("copied.at(-1)")


def test_the_failures_are_said(shown, monkeypatch):
    page = shown
    press(page, "Par mail")
    expect(said(page)).to_have_text("Donnez un titre à votre remarque.")
    expect(page.locator("#e80-name")).to_be_focused()

    def fails(_uri):
        raise OSError(1155, "no program")
    monkeypatch.setattr(liens, "_open_external", fails)
    fill(page)
    press(page, "Par mail")
    expect(said(page)).to_contain_text("Aucune messagerie ne s'est ouverte")
    press(page, "Sur GitHub")
    expect(said(page)).to_contain_text("Votre navigateur ne s'est pas ouvert")
    page.evaluate("window.clipboardBusy = true")
    press(page, "Copier")
    expect(said(page)).to_contain_text("n'a pas pu être copiée")


def test_a_double_click_opens_one_ticket(shown, opened):
    page = shown
    fill(page)
    page.evaluate("() => { const b = document.getElementById('e80-github'); b.click(); b.click(); }")
    expect(said(page)).to_contain_text("GitHub s'ouvre")
    assert len(opened) == 1


def test_the_remark_typed_survives_a_closing(shown):
    page = shown
    fill(page, title="Gardé", text="Texte gardé")
    press(page, "Fermer")
    page.get_by_role("button", name="Envoyer une remarque", exact=True).click()
    expect(page.locator("#e80-name")).to_have_value("Gardé")
    expect(page.locator("#e80-text")).to_have_value("Texte gardé")


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_window_fits_and_reads_in_both_themes(shown, theme):
    page = shown
    page.evaluate("(t) => { document.documentElement.dataset.theme = t; }", theme)
    fill(page, text="Quand je clique sur…")
    for size in ({"width": 1100, "height": 700}, {"width": 420, "height": 420}):
        page.set_viewport_size(size)
        if size["width"] == 420:
            page.locator("#e80-choose").click()
            press(page, "Copier")
            expect(said(page)).to_contain_text("copiée")
            expect(said(page)).to_be_in_viewport(ratio=1)
        box = dialog(page).bounding_box()
        assert box["x"] >= 0 and box["y"] >= 0
        assert box["x"] + box["width"] <= size["width"] and box["y"] + box["height"] <= size["height"]
        assert page.evaluate("() => { const d = document.getElementById('e80-dialog');"
                             " return d.scrollWidth <= d.clientWidth; }")
        # E80_CAPTURES names a folder: the captures given to the user
        if os.environ.get("E80_CAPTURES"):
            page.screenshot(path=Path(os.environ["E80_CAPTURES"]) / f"remarque-{theme}-{size['width']}.png")
