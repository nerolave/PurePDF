"""Step 52, points 8 and 10: the two buttons of the journal in « À Propos », the truncated PDF.

The server runs in the process of the test: ``journal.open_with_system`` is replaced, so no test
ever opens a real program.
"""

from __future__ import annotations

import re

from playwright.sync_api import expect

from app.engine import journal
from conftest import open_bytes_in_page, wait_open
from fixtures import e52_pdfs

WARNING = "des pages peuvent manquer"


def _privacy(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="À propos", exact=True).click()
    section = page.locator("#panel-slot section.about-sec", has=page.locator("#about-privacy"))
    expect(section).to_be_visible()
    return section


def test_point8_open_the_journal_when_there_is_none_yet(page, monkeypatch, _preferences_file):
    opened = []
    monkeypatch.setattr(journal, "open_with_system", opened.append)
    target = _preferences_file.parent / journal.NAME
    assert not target.exists()
    section = _privacy(page)
    section.get_by_role("button", name="Ouvrir le journal", exact=True).click()
    expect(page.locator(".message.info").last).to_contain_text("journal")
    assert opened == [str(target)]
    assert target.read_bytes() == b""


def test_point8_clear_the_journal_asks_first(page, _preferences_file):
    section = _privacy(page)
    answers = []

    def answer(dialog):
        answers.append(dialog.message)
        dialog.dismiss() if len(answers) == 1 else dialog.accept()

    page.on("dialog", answer)
    # nothing to clear yet: no error
    section.get_by_role("button", name="Effacer le journal", exact=True).click()
    section.get_by_role("button", name="Effacer le journal", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("Journal effacé.")
    target = _preferences_file.parent / journal.NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("2026-11-29 10:00:00\tKeyError\tGET /api/x\t-\n", encoding="utf-8")
    (target.parent / journal.OLD_NAME).write_text("old\n", encoding="utf-8")
    section.get_by_role("button", name="Effacer le journal", exact=True).click()
    # the same message again: one line, counted twice (Editor.notify)
    expect(page.locator(".message.success", has_text="Journal effacé.")).to_have_attribute(
        "aria-label", re.compile(r"\(2 fois\)"))
    assert len(answers) == 3 and "Effacer le journal" in answers[0]
    assert not target.exists() and not (target.parent / journal.OLD_NAME).exists()


def test_point8_the_five_sections_stay(page):
    _privacy(page)
    expect(page.locator("#panel-slot section.about-sec")).to_have_count(5)


def test_point10_a_truncated_pdf_warns_once(page):
    open_bytes_in_page(page, "coupe.pdf", e52_pdfs.truncated())
    wait_open(page, "coupe.pdf", 4)
    warnings = page.locator(".message.warning", has_text=WARNING)
    expect(warnings).to_have_count(1)
    expect(warnings).to_contain_text("« Enregistrer » remplacerait l'original")
    assert page.evaluate("Editor.state.doc.repaired") is True
    # an operation and a refresh are no new opening
    page.evaluate("Editor.api('/api/pages/rotate', {json: {all: true, delta: 90}}).then(() => Editor.refresh())")
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(warnings).to_have_count(1)
    assert "×" not in (warnings.first.get_attribute("aria-label") or "")


def test_point10_a_healthy_pdf_shows_no_warning(page):
    open_bytes_in_page(page, "sain.pdf", e52_pdfs.healthy())
    wait_open(page, "sain.pdf", 3)
    page.wait_for_timeout(300)
    expect(page.locator(".message.warning", has_text=WARNING)).to_have_count(0)
    assert page.evaluate("Editor.state.doc.repaired") is False
