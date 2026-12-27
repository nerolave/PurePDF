"""After « Rendre le texte modifiable » (2026-12-27): the card of the panel « Corriger » undoes the
conversion, or does it again with one of the two local readers. The readers are replaced."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import document, ia, ia_moteur, ia_pieces, ocr
from fixtures import e05_pdfs, e35_pdfs
from test_fix_conversion_ia import page_lines

CONVERT = "Rendre le texte modifiable"
LETTER = e35_pdfs.letter(150)


@pytest.fixture
def modes(monkeypatch):
    """The modes installed; what they read is the letter, with one word that only they give."""
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    there = set()

    def status():
        one = {m: {"installed": m in there, "error": None, "size": 1 if m in there else None, "progress": None,
                   "phase": "installe" if m in there else "absent"} for m in ia_pieces.MODES}
        return {"available": True, "reason": None, "modes": one}

    lines = page_lines(LETTER, {LETTER.lines[0][0]: LETTER.lines[0][0].replace("Martin", "Lectia")})
    monkeypatch.setattr(ia_pieces, "reason", lambda: None)
    monkeypatch.setattr(ia_pieces, "status", status)
    monkeypatch.setattr(ia_pieces, "installed", lambda mode: {"x": 1} if mode in there else None)
    monkeypatch.setattr(ia_pieces, "check", lambda mode, names=None: {n: n for n in names or ()})
    monkeypatch.setattr(ia, "_apart", lambda *a: [list(line) for line in lines])
    monkeypatch.setattr(ia_moteur, "read", lambda *a: pytest.fail("no line is doubtful"))
    monkeypatch.setattr(ia, "_now", None)
    return there


def words() -> list:
    with document.locked() as doc:
        return [w[4] for w in doc[0].get_text("words")]


def card(page):
    return page.locator("#scanedit-after")


def converted(page, ui):
    """The letter open and converted by the ordinary reading, the card in view."""
    ui.open_bytes(page, "lettre.pdf", LETTER.data)
    ui.wait_open(page, "lettre.pdf", 1)
    ui.open_task(page, "Corriger")
    page.get_by_role("button", name=CONVERT, exact=True).click()
    page.locator("#scanedit-dialog").get_by_role("button", name=CONVERT, exact=True).click()
    expect(card(page)).to_be_visible(timeout=30000)
    assert "Martin" in words()


def test_the_conversion_is_undone_from_its_card(modes, make_page, server, ui):
    page = make_page(server)
    converted(page, ui)
    expect(card(page)).to_contain_text("Si la conversion ne vous convient pas, annulez-la, ou essayez l'une des deux IA locales.")
    expect(page.locator("#messages")).to_contain_text("annulez-la ou essayez une IA locale dans le panneau « Corriger »")
    card(page).get_by_role("button", name="Annuler la conversion").click()
    expect(card(page)).to_be_hidden()
    expect(page.locator(".message.info").last).to_contain_text("le scan est revenu comme avant")
    assert words() == []
    # the scan is found again: it can be converted another way
    expect(page.locator("#scanedit-lead")).to_be_visible()
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_another_reading_replaces_the_conversion_in_one_step(modes, make_page, server, ui):
    modes.add("rapide")
    page = make_page(server)
    converted(page, ui)
    card(page).get_by_role("button", name="Essayer une IA locale…").click()
    dialog = page.locator("#scanedit-dialog")
    expect(dialog.get_by_role("heading", name="Essayer une IA locale")).to_be_visible()
    expect(dialog.get_by_role("radio", name="Lecture rapide")).to_be_checked()
    expect(dialog.get_by_role("radio", name="Lecture ordinaire")).to_be_hidden()
    expect(dialog.get_by_role("radio", name="La page affichée")).to_be_hidden()
    dialog.get_by_role("button", name="Relire avec cette IA").click()
    expect(card(page)).to_contain_text("par « Lecture rapide »", timeout=30000)
    expect(card(page)).to_contain_text("essayez l'autre IA locale")
    assert "Lectia" in words() and words().count("Martin") == 1  # the one of the signature
    # one step only: the ordinary conversion is not under it
    card(page).get_by_role("button", name="Annuler la conversion").click()
    expect(card(page)).to_be_hidden()
    assert words() == [] and page.evaluate("Editor.state.doc.can_undo") is False


def test_a_reader_not_installed_offers_its_installation_and_keeps_the_conversion(modes, make_page, server, ui):
    page = make_page(server)
    converted(page, ui)
    card(page).get_by_role("button", name="Essayer une IA locale…").click()
    dialog = page.locator("#scanedit-dialog")
    expect(dialog.get_by_role("button", name="Relire avec cette IA")).to_be_disabled()
    for name in ("Analyse poussée", "Lecture rapide"):
        dialog.get_by_role("radio", name=name).check()
        expect(dialog.get_by_role("button", name=f"Installer ({name})")).to_be_visible()
        expect(dialog.get_by_role("button", name="Installer (")).to_have_count(1)
    # installed meanwhile (here, or in the options): the button opens
    modes.add("poussee")
    page.evaluate("Editor.ia.refresh()")
    expect(dialog.get_by_role("button", name="Relire avec cette IA")).to_be_disabled()
    dialog.get_by_role("radio", name="Analyse poussée").check()
    expect(dialog.get_by_role("button", name="Installer (")).to_have_count(0)
    expect(dialog.get_by_role("button", name="Relire avec cette IA")).to_be_enabled()
    dialog.get_by_role("button", name="Fermer").last.click()
    expect(dialog).to_be_hidden()
    expect(card(page)).to_be_visible()
    assert "Martin" in words()


def test_the_first_window_offers_the_readers_too(modes, make_page, server, ui):
    modes.add("rapide")
    page = make_page(server)
    ui.open_bytes(page, "lettre.pdf", LETTER.data)
    ui.wait_open(page, "lettre.pdf", 1)
    ui.open_task(page, "Corriger")
    page.get_by_role("button", name=CONVERT, exact=True).click()
    dialog = page.locator("#scanedit-dialog")
    expect(dialog.get_by_role("radio", name="Lecture ordinaire")).to_be_checked()
    dialog.get_by_role("radio", name="Lecture rapide").check()
    dialog.get_by_role("button", name=CONVERT, exact=True).click()
    expect(card(page)).to_contain_text("par « Lecture rapide »", timeout=30000)
    assert "Lectia" in words()


def test_the_card_leaves_once_the_conversion_is_not_the_last_change(modes, make_page, server, ui):
    page = make_page(server)
    converted(page, ui)
    page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}).then(() => Editor.refresh())")
    expect(card(page)).to_be_hidden()


def test_no_reader_is_offered_where_they_do_not_exist(modes, monkeypatch, make_page, server, ui):
    status = ia_pieces.status()
    monkeypatch.setattr(ia_pieces, "status", lambda: {**status, "available": False, "reason": "system"})
    page = make_page(server)
    converted(page, ui)
    expect(card(page).get_by_role("button", name="Essayer une IA locale…")).to_be_hidden()
    expect(card(page)).to_contain_text("Si la conversion ne vous convient pas, annulez-la.")
    expect(card(page).get_by_role("button", name="Annuler la conversion")).to_be_visible()
