"""B08: a click on another block dropped the text typed in the open zone, without a word.

Recette 07, point 10: only Échap or « Annuler » close the zone without writing.
A user types a sentence in the zone, then clicks the next block of the page: the
zone closed, a new zone opened on the other block, and the typed sentence was gone.
Expected: while the zone holds a modified text, a click on another block asks
« Abandonner le texte en cours de modification ? »; refused, the zone stays open
with its text; accepted, the other block opens. A zone left unmodified closes
without a question.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e07_pdfs

TYPED = " PHRASE AJOUTEE PAR LUTILISATEUR"
QUESTION = "Abandonner le texte en cours de modification\u00a0?"


def _at(page, rect):
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    return {"x": (rect[0] + rect[2]) / 2 * s, "y": (rect[1] + rect[3]) / 2 * s}


def _open(page, ui):
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    blocks = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")["blocks"]
    mixed = next(b for b in blocks if "passage rouge" in b["text"])
    item = next(b for b in blocks if b["type"] == "liste")
    tool = ui.command(page, "Modifier le paragraphe")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    page.locator("#page-image").click(position=_at(page, mixed["display_rect"]))
    expect(page.get_by_role("textbox", name="Paragraphe à modifier")).to_be_visible()
    return mixed, item


def test_clicking_another_block_asks_before_dropping_the_typed_text(page, ui):
    mixed, item = _open(page, ui)
    zone = page.locator(".e07-zone")
    page.keyboard.press("Control+End")
    page.keyboard.type(TYPED)
    expect(zone).to_contain_text(TYPED.strip())  # precondition: typed in the zone
    revision = page.evaluate("Editor.state.doc.revision")

    answer = {"accept": False}
    asked = []

    def on_dialog(d):
        asked.append(d.message)
        d.accept() if answer["accept"] else d.dismiss()

    page.on("dialog", on_dialog)
    page.locator("#page-image").click(position=_at(page, item["display_rect"]))
    page.wait_for_timeout(500)
    assert asked == [QUESTION]
    expect(zone).to_have_count(1)
    expect(zone).to_contain_text(TYPED.strip())
    assert " ".join(zone.inner_text().split()).startswith("Ce paragraphe mêle")
    assert page.evaluate("Editor.state.doc.revision") == revision

    answer["accept"] = True
    page.locator("#page-image").click(position=_at(page, item["display_rect"]))
    expect(zone).to_have_count(1)
    expect(zone).to_have_text(item["text"])
    assert asked == [QUESTION, QUESTION]
    assert page.evaluate("Editor.state.doc.revision") == revision


def test_an_unmodified_zone_closes_without_a_question(page, ui):
    _mixed, item = _open(page, ui)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    page.locator("#page-image").click(position=_at(page, item["display_rect"]))
    expect(page.locator(".e07-zone")).to_have_text(item["text"])
    assert asked == []
