"""Step 93: a name of another alphabet, from the document to the biffed copy and back, through the two
windows, by Playwright without a real window. Invented names."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f, e05_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder
from test_e86_partager import hands  # noqa: F401 - autouse
from test_e92_biffer import _biff, _create, _open, _row, tessdata  # noqa: F401 - tessdata is autouse
from test_e93_alphabets import AFTER, BEFORE, NAMES, scan, sheet, strange, text_of

pytestmark = pytest.mark.skipif(e05_pdfs.tessdata_dir() is None, reason="no tessdata")


def _add(page, value):
    page.get_by_role("button", name="Ajouter une valeur").click()
    page.locator("#biff").get_by_placeholder("").locator("visible=true").last.focus()
    page.keyboard.type(value)
    page.keyboard.press("Enter")


def _biffed(page, tmp_path, name):
    """The copy of a page that holds ``name``, made with a new index."""
    _open(page, tmp_path, sheet(f"{BEFORE} {name}, {AFTER}", "Conseillère : Mme Claire Vernolle"), "Relevé.pdf")
    _biff(page)
    page.locator("#biff-index").click()
    page.locator("#biff-ask").get_by_label("Nom de l'index").fill("Dossier Exemple")
    page.locator("#biff-ask").get_by_role("button", name="Créer").click()
    expect(page.locator("#biff-ask")).to_be_hidden()
    # the window closes before the rows of the new index are drawn: the replacement read was the old one
    expect(page.locator("#biff-index")).to_have_attribute("aria-pressed", "true")
    if not _row(page, name).count():
        _add(page, name)
    expect(_row(page, name)).to_have_count(1)
    return tmp_path / "copie.pdf"


def _put_back(page, copy):
    page.locator("#biff-done").get_by_role("button").last.click()
    page.evaluate("p => Editor._openPath(p)", str(copy))
    expect(page.locator("#doc-name")).to_have_text(copy.name)
    page.evaluate("Editor.retour()")
    return page.locator("#back tbody tr[data-row]")


def test_a_cyrillic_name_goes_and_comes_back(page, tmp_path):
    name = NAMES["cyrillic"]
    copy = _biffed(page, tmp_path, name)
    field = _row(page, name).locator(".in")
    given = field.input_value()
    assert given and not strange(given)
    field.fill("模型")                                     # no font of a page writes it: the Latin one stays
    field.press("Tab")
    expect(page.locator("#biff")).to_contain_text("il reste en lettres latines")
    expect(field).to_have_value(given)
    _create(page, copy)
    assert strange(text_of(copy.read_bytes())) == ""
    rows = _put_back(page, copy)
    row = rows.filter(has_text=name)
    expect(row).to_have_count(1, timeout=30_000)
    expect(row.locator("input")).to_be_checked()
    page.get_by_role("button", name="Créer la copie").click()
    f.answer_path(page, tmp_path / "vraie.pdf")
    expect(page.locator("#back-done")).to_be_visible(timeout=60_000)
    assert name in " ".join(text_of((tmp_path / "vraie.pdf").read_bytes()).split())


def test_an_arabic_name_comes_back_in_a_text_and_the_page_says_it_cannot(page, tmp_path):
    name = NAMES["arabic"]
    copy = _biffed(page, tmp_path, name)
    given = _row(page, name).locator(".in").input_value()
    _create(page, copy)
    assert strange(text_of(copy.read_bytes())) == ""
    rows = _put_back(page, copy)
    row = rows.filter(has_text=name)
    expect(row).to_have_count(1, timeout=30_000)
    expect(row.locator("input")).to_be_disabled()
    expect(row).to_contain_text("PurePDF ne sait pas écrire cet alphabet dans une page")
    expect(row).to_contain_text("Impossible")
    page.get_by_role("button", name="Texte collé").click()
    page.get_by_label("Texte à convertir").fill(f"Bonjour {given}, compte 1.")
    page.locator("#back-indexes").select_option(label="Dossier Exemple")
    expect(page.locator("#back-ok")).to_be_enabled(timeout=20_000)
    page.locator("#back-ok").click()
    expect(page.get_by_role("textbox", name="Texte converti")).to_have_value(f"Bonjour {name}, compte 1.")


def test_a_scan_says_that_only_latin_letters_are_read(page, tmp_path):
    _open(page, tmp_path, scan(sheet(f"{BEFORE} {NAMES['cyrillic']}, {AFTER}")), "Scan.pdf")
    _biff(page)
    _add(page, NAMES["chinese"])
    expect(page.locator("#biff")).to_contain_text("il ne lit que les lettres latines")
    page.keyboard.press("Control+A")
    page.keyboard.type(NAMES["cyrillic"])
    page.keyboard.press("Enter")
    expect(_row(page, NAMES["cyrillic"])).to_have_count(1, timeout=20_000)
    _create(page, tmp_path / "copie.pdf")
    expect(page.locator("#biff-done")).to_contain_text("Un nom d'un autre alphabet peut rester visible")
