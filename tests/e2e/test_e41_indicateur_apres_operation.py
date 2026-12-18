"""Step 41, ergonomics pass: what the human sees after an operation on a scan already read.

Recette 41 (head): after an operation on a scan already read, « Lecture du texte de la page N… »
shows only for the page whose image changed. In the real page (selection.js), on a scan of four
pages read by a fake OCR (a function of the image, ``_fake_read`` of test_e41_lecture_gardee, a
little slowed so that the note is seen): rotate page 2, delete page 4, undo twice. Every text the
note shows is recorded by a MutationObserver; the words of each page are read in its layer.
"""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as F2
from fixtures import e41_pdfs as F

SMALL = (300, 424)
NOTES = """() => { window.__notes = []; const n = document.getElementById('sel-reading');
  new MutationObserver(() => { if (!n.hidden && n.textContent) window.__notes.push(n.textContent); })
    .observe(n, {attributes: true, childList: true, characterData: true, subtree: true}); }"""


@pytest.fixture
def reads(monkeypatch):
    from app.engine import ocr, selection
    from test_e41_lecture_gardee import _fake_read

    calls: list[str] = []

    def counted(data: bytes, tessdata: str) -> dict:
        time.sleep(0.4)  # the note stays up a moment (no measure of time is made)
        got = _fake_read(data, tessdata)
        calls.append(got["words"][0][1])
        return got

    monkeypatch.setattr(selection, "_read_apart", counted)
    monkeypatch.setattr(ocr, "status", lambda: {"available": True, "folder": "fake", "missing": [],
                                                "variable": None})
    monkeypatch.setattr(ocr, "_tessdata", lambda: "fake")
    return calls


def _settled(page, calls, count):
    page.wait_for_function("() => true")
    deadline = 200
    while len(calls) < count and deadline:
        page.wait_for_timeout(100)
        deadline -= 1
    assert len(calls) == count, f"expected {count} reads, got {len(calls)}: {calls}"
    expect(page.locator("#sel-reading")).to_be_hidden(timeout=15000)
    page.wait_for_timeout(800)  # a reading that would start late has the time to show
    assert len(calls) == count, f"a late read: {calls}"


def _words(page, n):
    slot = page.locator(f'.page-slot[data-page="{n}"]')
    slot.scroll_into_view_if_needed()
    page.wait_for_function(
        """n => { const l = document.querySelector('.page-slot[data-page="' + n + '"] > .sel-layer');
                  return l && l.dataset.rev === String(Editor.state.doc.revision)
                    && l.querySelectorAll('.sel-w').length > 0; }""", arg=n, timeout=15000)
    return page.locator(f'.page-slot[data-page="{n}"] > .sel-layer .sel-w').all_text_contents()


def _notes(page):
    return page.evaluate("() => { const n = window.__notes.slice(); window.__notes = []; return n; }")


def test_the_reading_note_names_only_the_page_whose_image_changed(make_page, server, reads):
    page = make_page(server)
    page.evaluate(NOTES)
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "scan.pdf", "mimeType": "application/pdf",
                                    "buffer": F.scan_pdf(4, size=SMALL)}])
    expect(page.locator("#doc-name")).to_have_text("scan.pdf")
    _settled(page, reads, 4)
    first = _notes(page)
    assert sorted(set(first)) == [f"Lecture du texte de la page {n}…" for n in (1, 2, 3, 4)], first
    before = [_words(page, n) for n in range(4)]
    assert len({tuple(w) for w in before}) == 4, before

    # rotate page 2: its note alone, then its new words; the other pages keep theirs
    _notes(page)
    rev = page.evaluate("Editor.state.doc.revision")
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Pages", exact=True).click()
    F2.thumb(page, 2).click()
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    page.wait_for_function("r => Editor.state.doc.revision !== r", arg=rev)
    _settled(page, reads, 5)
    seen = _notes(page)
    assert set(seen) == {"Lecture du texte de la page 2…"}, f"notes after the rotation of page 2: {seen}"
    turned = [_words(page, n) for n in range(4)]
    assert turned[1] != before[1], "page 2 kept the words of its image before the rotation"
    assert [turned[n] for n in (0, 2, 3)] == [before[n] for n in (0, 2, 3)], turned

    # delete page 4: nothing to read, no note, the three pages left keep their words
    rev = page.evaluate("Editor.state.doc.revision")
    F2.thumb(page, 4).click(button="right")
    menu = page.get_by_role("menu", name="Pages")
    expect(menu).to_be_visible()
    menu.get_by_role("menuitem", name="Supprimer", exact=True).click()
    expect(page.locator(".thumb")).to_have_count(3)
    page.wait_for_function("r => Editor.state.doc.revision !== r", arg=rev)
    _settled(page, reads, 5)
    assert _notes(page) == [], "a note showed after the deletion of page 4"
    assert [_words(page, n) for n in range(3)] == turned[:3]

    # undo the deletion, then the rotation: every image was read already, no note, no OCR
    for expected in (turned, before):
        rev = page.evaluate("Editor.state.doc.revision")
        page.keyboard.press("Control+z")
        page.wait_for_function("r => Editor.state.doc.revision !== r", arg=rev)
        expect(page.locator(".thumb")).to_have_count(4)
        _settled(page, reads, 5)
        seen = _notes(page)
        assert seen == [], f"notes after an undo: {seen}"
        got = [_words(page, n) for n in range(4)]
        assert got == expected, got
