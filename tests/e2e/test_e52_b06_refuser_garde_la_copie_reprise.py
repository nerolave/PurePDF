"""Step 52, B06: with two copies of rescue, the way out without loss of « Reprendre » of the second.

un.pdf taken (modified), « Reprendre deux.pdf » asks a question that names un.pdf and deux.pdf and
says « Annuler » then « Fermer ». Refused: un.pdf stays open and modified, the proposal stays on
deux.pdf; « Fermer » then gives back the page, un.pdf can be saved, deux.pdf stays in secours/ for
the next launch. « Jeter deux.pdf » with un.pdf taken never touches un.pdf.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e52_b06_avec_deux_copies_de_secours_reprendre import _names
from test_e52_copie_de_secours import Served, _document, _open_and_change, _wait_copy


def _two_copies_and_un_taken(tmp_path, make_page, prefs, started, answer):
    for name in ("un.pdf", "deux.pdf"):
        s = Served(tmp_path / f"run{len(started)}", prefs)
        started.append(s)
        _open_and_change(s, _document(tmp_path, name))
        _wait_copy(prefs, len(started))
        s.kill()
    third = Served(tmp_path / "run9", prefs)
    started.append(third)
    page = make_page(third)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept() if answer(d.message) else d.dismiss()))
    dialog = page.locator("#secours-dialog")
    expect(dialog.locator(".secours-copy")).to_have_count(2)
    dialog.get_by_role("button", name="Reprendre un.pdf").click()
    expect(page.locator("#doc-name")).to_have_text("un.pdf")
    expect(dialog.locator(".secours-copy")).to_have_count(1)
    assert third.http.get("/api/document").json()["modified"]
    return third, page, dialog, asked


def test_refusing_keeps_the_copy_taken_open_and_savable(tmp_path, make_page, _preferences_file):
    started = []
    try:
        third, page, dialog, asked = _two_copies_and_un_taken(
            tmp_path, make_page, _preferences_file, started, answer=lambda m: False)
        dialog.get_by_role("button", name="Reprendre deux.pdf").click()
        page.wait_for_timeout(500)
        assert len(asked) == 1, asked
        assert "« un.pdf »" in asked[0] and "« deux.pdf »" in asked[0], asked
        assert "Annuler" in asked[0] and "Fermer" in asked[0], asked
        doc = third.http.get("/api/document").json()
        assert doc["name"] == "un.pdf" and doc["modified"], doc
        assert page.evaluate("document.getElementById('secours-dialog').open") is True
        expect(dialog.get_by_role("button", name="Reprendre deux.pdf")).to_be_focused()

        dialog.get_by_role("button", name="Fermer").click()
        assert page.evaluate("document.getElementById('secours-dialog').open") is False
        expect(page.locator("#btn-save")).to_be_enabled()
        assert "deux.pdf" in _names(_preferences_file)
        assert third.http.get("/api/document").json()["name"] == "un.pdf"
    finally:
        for s in started:
            s.kill()


def test_throwing_the_other_copy_keeps_the_copy_taken(tmp_path, make_page, _preferences_file):
    started = []
    try:
        third, page, dialog, asked = _two_copies_and_un_taken(
            tmp_path, make_page, _preferences_file, started, answer=lambda m: True)
        dialog.get_by_role("button", name="Jeter deux.pdf").click()
        expect(dialog).not_to_be_visible()
        assert len(asked) == 1 and "« deux.pdf »" in asked[0], asked
        doc = third.http.get("/api/document").json()
        assert doc["name"] == "un.pdf" and doc["modified"], doc
        assert "deux.pdf" not in _names(_preferences_file)
    finally:
        for s in started:
            s.kill()
