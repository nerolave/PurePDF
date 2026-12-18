"""B09: turning on another text tool dropped the text typed in the open zone, without a word.

Recette 07, point 10: only Échap or « Annuler » close the zone without writing.
A user types a sentence in the zone of « Modifier le paragraphe », then clicks
« Corriger le texte »: the mode was turned off, the zone removed, the sentence gone.
Expected, for every gesture that would close a modified zone otherwise than by
Valider, Annuler or Échap (another tool, « Modifier la ligne », the same tool turned
off, another page, Ctrl+Z or Ctrl+Y, Ouvrir): the page asks « Abandonner le texte en cours de
modification ? »; refused, the zone stays open with its text and the gesture is not
done; accepted, the zone closes and the gesture is done.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e07_pdfs

TYPED = " PHRASE AJOUTEE PAR LUTILISATEUR"
QUESTION = "Abandonner le texte en cours de modification\u00a0?"


def _at(page, rect):
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    return {"x": (rect[0] + rect[2]) / 2 * s, "y": (rect[1] + rect[3]) / 2 * s}


def _typed_zone(page, ui, write_first=False, undo=False):
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    tool = ui.command(page, "Modifier le paragraphe")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")

    def open_mixed():
        blocks = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")["blocks"]
        mixed = next(b for b in blocks if "passage rouge" in b["text"] or b["index"] == 3)
        page.locator("#page-image").click(position=_at(page, mixed["display_rect"]))
        expect(page.locator(".e07-zone")).to_be_visible()

    if write_first:  # gives Ctrl+Z and Ctrl+Y something to do
        open_mixed()
        page.keyboard.press("Control+End")
        page.keyboard.type(" A")
        page.keyboard.press("Control+Enter")
        expect(page.locator(".message.success").last).to_have_text("Paragraphe modifié.")
        page.wait_for_function("Editor.state.doc.can_undo")
        if undo:  # gives Ctrl+Y something to do
            page.locator("#btn-undo").click()
            page.wait_for_function("Editor.state.doc.can_redo")
    open_mixed()
    page.keyboard.press("Control+End")
    page.keyboard.type(TYPED)
    expect(page.locator(".e07-zone")).to_contain_text(TYPED.strip())
    return tool


def _answer(page):
    state = {"accept": False, "asked": []}

    def on_dialog(d):
        state["asked"].append(d.message)
        d.accept() if state["accept"] else d.dismiss()

    page.on("dialog", on_dialog)
    return state


def _kept(page):
    zone = page.locator(".e07-zone")
    expect(zone).to_have_count(1)
    expect(zone).to_contain_text(TYPED.strip())


TOOLS = ["Corriger le texte", "Texte", "Modifier la ligne", "Modifier le paragraphe"]


@pytest.mark.parametrize("other", TOOLS)
def test_another_tool_asks_before_dropping_the_typed_text(page, ui, other):
    """Step 09 (recette point 9): while the zone is open the panel shows its formatting
    (« Mise en forme »), so the way to another tool starts by its task on the rail: that
    click is the gesture that asks. Refused, the zone, its formatting and the task stay;
    accepted, the zone closes, the task shows its list and the tool turns on."""
    tool = _typed_zone(page, ui)
    state = _answer(page)
    task = ui.task_of_command(page, other)
    rail = page.get_by_role("navigation", name="Tâches").get_by_role("button", name=task, exact=True)
    # the state of the tools is read where they are, shown or not
    tool = page.get_by_role("button", name="Modifier le paragraphe", exact=True, include_hidden=True)
    button = page.get_by_role("button", name=other, exact=True, include_hidden=True)
    pressed = button.get_attribute("aria-pressed")
    rail_pressed = rail.get_attribute("aria-pressed")
    rail.click()
    page.wait_for_timeout(300)
    assert state["asked"] == [QUESTION]
    _kept(page)
    expect(page.locator("#panel-slot")).to_be_visible()
    expect(tool).to_have_attribute("aria-pressed", "true")
    assert rail.get_attribute("aria-pressed") == rail_pressed  # the gesture was not done
    if other != "Modifier le paragraphe":
        assert button.get_attribute("aria-pressed") == pressed

    state["accept"] = True
    button = ui.command(page, other)
    expect(page.locator(".e07-zone")).to_have_count(0)
    assert state["asked"] == [QUESTION, QUESTION]
    button.click()
    expect(tool).to_have_attribute("aria-pressed", "false")
    if other != "Modifier le paragraphe":
        expect(button).to_have_attribute("aria-pressed", "true")


@pytest.mark.parametrize("keys", ["Control+z", "Control+y"])
def test_undo_redo_keys_ask_before_dropping_the_typed_text(page, ui, keys):
    _typed_zone(page, ui, write_first=True, undo=keys == "Control+y")
    state = _answer(page)
    revision = page.evaluate("Editor.state.doc.revision")
    page.locator(".e07-zone").evaluate("e => e.blur()")
    page.keyboard.press(keys)
    page.wait_for_timeout(500)
    assert state["asked"] == [QUESTION]
    _kept(page)
    assert page.evaluate("Editor.state.doc.revision") == revision

    state["accept"] = True
    page.keyboard.press(keys)
    expect(page.locator(".e07-zone")).to_have_count(0)
    page.wait_for_function(f"Editor.state.doc.revision !== {revision}")


def test_undo_button_asks_too(page, ui):
    _typed_zone(page, ui, write_first=True)
    state = _answer(page)
    revision = page.evaluate("Editor.state.doc.revision")
    page.locator("#btn-undo").click()
    page.wait_for_timeout(500)
    assert state["asked"] == [QUESTION]
    _kept(page)
    assert page.evaluate("Editor.state.doc.revision") == revision


def test_an_unmodified_zone_closes_without_a_question(page, ui):
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    blocks = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: 0}})")["blocks"]
    tool = ui.command(page, "Modifier le paragraphe")
    tool.click()
    page.locator("#page-image").click(position=_at(page, blocks[3]["display_rect"]))
    expect(page.locator(".e07-zone")).to_be_visible()
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    ui.command(page, "Corriger le texte").click()
    expect(page.locator(".e07-zone")).to_have_count(0)
    assert asked == []


def test_another_page_asks_before_dropping_the_typed_text(page, ui):
    import pymupdf

    doc = pymupdf.open(stream=e07_pdfs.CASES["rapport"]["build"](), filetype="pdf")
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    ui.open_bytes(page, "deux.pdf", data)
    ui.wait_open(page, "deux.pdf", 2)
    page.wait_for_function("document.getElementById('page-image').complete")
    blocks = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: 0}})")["blocks"]
    ui.command(page, "Modifier le paragraphe").click()
    page.locator("#page-image").click(position=_at(page, blocks[3]["display_rect"]))
    expect(page.locator(".e07-zone")).to_be_visible()
    page.keyboard.press("Control+End")
    page.keyboard.type(TYPED)
    expect(page.locator(".e07-zone")).to_contain_text(TYPED.strip())
    state = _answer(page)
    page.get_by_role("button", name="Page 2", exact=True).click()
    page.wait_for_timeout(300)
    assert state["asked"] == [QUESTION]
    _kept(page)
    assert page.evaluate("Editor.state.page") == 0
    state["accept"] = True
    page.get_by_role("button", name="Page 2", exact=True).click()
    page.wait_for_function("Editor.state.page === 1")
    expect(page.locator(".e07-zone")).to_have_count(0)
