"""Review of the page, finding 4 (pages.js and richtext.js): a write in flight is not sent twice.

Defect: « Supprimer » (button and the Suppr key of the thumbnails) and the « Valider » of
« Modifier le paragraphe » read the state at the gesture and send a POST, nothing marking the
write as running. A double click, two presses or a held key sent it twice: two pages deleted
where one was asked; an error « Le document a changé depuis le choix du bloc » after the success
of a paragraph.

The replies are delayed so that the second gesture arrives while the first write is in flight.
"""

from __future__ import annotations

import time

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e07_pdfs


def _slow(page, pattern: str, delay: float = 0.4) -> list[str]:
    """Delay every request matching ``pattern``; returns the list its calls are added to.

    Called before the document is opened: Playwright loses a request sent just after ``page.route``
    when others (the thumbnails) are in flight as the interception starts (2 runs out of 60 on a
    loaded PC, 2026-12-17: the page was deleted once, and ``calls`` stayed empty)."""
    calls: list[str] = []

    def handler(route):
        calls.append(route.request.url)
        time.sleep(delay)
        route.continue_()

    page.route(pattern, handler)
    return calls


def _settled(page, calls: list[str]) -> None:
    """Give a second request the time to leave and to be answered."""
    page.wait_for_timeout(1200)
    page.evaluate("Editor.refresh()")


def test_double_click_on_supprimer_deletes_one_page(page):
    calls = _slow(page, "**/api/pages/delete")
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    page.get_by_role("button", name="Supprimer", exact=True).dblclick()
    f.wait_message(page, "success", "1 page supprimée")
    _settled(page, calls)
    assert len(calls) == 1, calls
    assert f.doc_state(page)["page_count"] == 4
    expect(page.locator(".message.error")).to_have_count(0)


def test_suppr_pressed_twice_deletes_one_page(page):
    calls = _slow(page, "**/api/pages/delete")
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    page.keyboard.press("Delete")
    page.keyboard.press("Delete")
    f.wait_message(page, "success", "1 page supprimée")
    _settled(page, calls)
    assert len(calls) == 1, calls
    assert f.doc_state(page)["page_count"] == 4


def test_suppr_held_deletes_one_page(page):
    """The repeats of a held key (keydown with repeat) delete nothing more, even once the first
    deletion is over."""
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    page.keyboard.down("Delete")
    f.wait_message(page, "success", "1 page supprimée")
    expect(page.locator(".thumb")).to_have_count(4)
    for _ in range(3):
        page.keyboard.down("Delete")  # the key still down: a repeat
        page.wait_for_timeout(150)
    page.keyboard.up("Delete")
    page.wait_for_timeout(500)
    assert f.doc_state(page)["page_count"] == 4
    # released then pressed again: a new gesture, which deletes
    page.keyboard.press("Delete")
    expect(page.locator(".thumb")).to_have_count(3)


def test_double_click_on_valider_writes_the_paragraph_once(page, ui):
    calls = _slow(page, "**/api/richtext/write")
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    button = ui.command(page, "Modifier la ligne")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    rect = a["blocks"][2]["lines"][1]["display_rect"]
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    page.locator("#page-image").click(position={"x": (rect[0] + rect[2]) / 2 * s,
                                                "y": (rect[1] + rect[3]) / 2 * s})
    page.locator(".e07-zone").click()
    page.keyboard.press("Control+a")
    page.keyboard.type("seule ligne changée")
    page.get_by_role("toolbar", name="Mise en forme du texte").get_by_role("button", name="Valider").dblclick()
    expect(page.locator(".message.success").last).to_have_text("Ligne modifiée.")
    _settled(page, calls)
    assert len(calls) == 1, calls
    expect(page.locator(".message.error")).to_have_count(0)
    assert page.evaluate("Editor.state.doc.can_undo")
    page.locator("body").press("Control+z")
    expect(page.locator(".message.error")).to_have_count(0)
    assert not page.evaluate("Editor.api('/api/document')")["can_undo"]
