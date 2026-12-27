"""Step 99-notes, the pass of ergonomics of 2026-12-25: what a person who reviews a document with others
loses, or is told wrongly, around the blocks of the comments. Each test falls because of the defect its
docstring tells, its precondition proved first by a reading of its own."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e88_annoter import F, click_word, pick
from test_e89_annotations import ITEMS, wait_items
from test_e89_barre_presentation import OFF, ON, in_the_window, key
from test_notes_blocs import by, card, item, opened, shown, until
from fixtures.e88_pdfs import lesson_pdf

CHANGED = "Texte changé dans le bloc"
SETTINGS = "async (json) => { await Editor.api('/api/annoter/settings', {method: 'PUT', json}); }"
OUT = """() => { const v = document.getElementById('viewer').getBoundingClientRect();
  return [...document.querySelectorAll('.marge-card')].filter((c) => { const r = c.getBoundingClientRect();
    return r.left < v.left || r.right > v.right + 1; }).length; }"""


def texts(page):
    return sorted(it["text"] for it in page.evaluate(ITEMS))


def writing(page):
    """The text of « Plus haut » being changed in its block, not validated yet."""
    card(page, "Plus haut").dblclick()
    area = page.locator(".marge-card textarea")
    expect(area).to_be_focused()
    area.fill(CHANGED)
    expect(area).to_have_value(CHANGED)
    assert "Plus haut" in texts(page) and CHANGED not in texts(page)


def in_file(path):
    with pymupdf.open(path) as doc:
        return [annot.info["content"] for page in doc for annot in page.annots()]


def saved_as(page, path):
    page.keyboard.press("Control+s")
    page.locator("#save-input").fill(str(path))
    page.keyboard.press("Enter")
    expect(page.locator("#messages")).to_contain_text("Document enregistré")
    assert page.evaluate("Editor.state.doc.modified") is False
    assert "Plus haut" in in_file(path)


def finger(page, selector):
    """A tap of the finger on a button: the press and its release come together."""
    box = page.locator(selector).bounding_box()
    page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


# ---- a text being changed in a block ----------------------------------------------------------

@pytest.mark.parametrize("way", ["F5", "doigt"])
def test_the_presentation_keeps_the_text_being_changed(finger_page, ui, way):  # noqa: F811
    """Defect: F5, or the button « Présentation » of the bar touched by a finger, while the text of a block
    is being changed throws that text away, without a word. Expected: it is kept (written), as it is by a
    click elsewhere and by the end of the presentation, or still open to be finished."""
    page = finger_page
    opened(page, ui, "fenetre")
    writing(page)
    if way == "F5":
        page.keyboard.press("F5")
    else:
        finger(page, "#btn-notes-present")
    page.wait_for_function(ON)
    page.wait_for_timeout(1000)
    key(page, "Escape")
    page.wait_for_function(OFF)
    page.wait_for_timeout(500)
    area = page.locator(".marge-card textarea")
    kept = CHANGED in texts(page) or (area.count() and area.input_value() == CHANGED)
    assert kept, f"the text typed is lost: {texts(page)}"


@pytest.mark.parametrize("way", ["fenetre", "doigt"])
def test_closing_never_drops_the_text_being_changed(finger_page, ui, tmp_path, way):  # noqa: F811
    """Defect: a document already saved, a text being changed in a block, then the cross of the window
    (Editor.askClose, what app/window.py calls) or « Fermer le document » touched by a finger: it closes at
    once, without a question, and the text is lost. Expected: the text is written first, or asked about, as
    a field of a form or a case of « Texte » being typed."""
    page = finger_page
    opened(page, ui, "fenetre")
    saved_as(page, tmp_path / "relu.pdf")
    writing(page)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    if way == "doigt":
        finger(page, "#btn-close")
    else:
        page.evaluate("() => { Editor.askClose(false); }")
    page.wait_for_timeout(1500)
    question = bool(asked) or page.locator("dialog[open]").count() > 0
    kept = page.evaluate("!!Editor.state.doc") and CHANGED in texts(page)
    assert question or kept, "closed without a question, the text typed is lost"


def test_ctrl_s_in_the_text_of_a_block_saves_or_says_why(page, ui, tmp_path):
    """Defect: Ctrl+S while the text of a block is being changed does nothing and says nothing, whereas the
    menu « Enregistrer » announces this key: the person believes her correction saved. Expected: the text is
    written and the file saved, as from a field of a form being typed, or a message."""
    opened(page, ui, "fenetre")
    path = tmp_path / "relu.pdf"
    saved_as(page, path)
    writing(page)
    said = page.locator("#messages").inner_text()
    page.keyboard.press("Control+s")
    page.wait_for_timeout(1500)
    told = page.locator("#messages").inner_text() != said or page.locator("dialog[open]").count() > 0
    assert CHANGED in in_file(path) or told, "nothing saved, nothing said"


def test_annuler_never_takes_another_comment_away_for_a_text_being_changed(finger_page, ui):  # noqa: F811
    """Defect: « Annuler » of the top bar touched by a finger while the text of a block is being changed
    takes back the gesture before (here the last comment added disappears), then refuses the text (« Le
    document vient de changer. Recommencez. »). Expected: it takes back, at most, the change in progress."""
    page = finger_page
    opened(page, ui, "fenetre")
    by(page, "Camille", "Ajouté en dernier", 380, 260)
    wait_items(page, 4)
    page.wait_for_timeout(300)
    writing(page)
    finger(page, "#btn-undo")
    page.wait_for_timeout(1500)
    assert "Ajouté en dernier" in texts(page), f"another comment was taken away: {texts(page)}"


# ---- a block moved by the keyboard ------------------------------------------------------------

@pytest.mark.parametrize("mode", ["f5", "fenetre"])
def test_ctrl_z_right_after_alt_and_an_arrow_takes_back_the_move_only(page, ui, mode):
    """Defect: a block moved by Alt and an arrow, then Ctrl+Z at once: the move is not written yet, so
    Ctrl+Z takes back the gesture before it (here the importance of the comment). Expected: one step for
    each move, the last one first."""
    opened(page, ui, mode)
    card(page, "Plus haut").click(button="right")
    page.get_by_role("menuitem", name="Importance : Important", exact=True).click()
    until(page, lambda: item(page, "Plus haut")["level"] == "important", "no importance")
    page.wait_for_timeout(400)
    card(page, "Plus haut").focus()
    page.keyboard.press("Alt+ArrowDown")
    page.wait_for_timeout(250)
    page.keyboard.press("Control+z")
    page.wait_for_timeout(1500)
    now = item(page, "Plus haut")
    assert now["level"] == "important", "Ctrl+Z took the importance away, not the move"
    assert now["place"] is None


def test_ctrl_s_right_after_alt_and_an_arrow_saves_the_place(page, ui, tmp_path):
    """Defect: a block moved by Alt and an arrow, then Ctrl+S at once: « Aucune modification à enregistrer »,
    while the block has just moved on the screen. Expected: the place is in the file."""
    opened(page, ui, "fenetre")
    path = tmp_path / "relu.pdf"
    saved_as(page, path)
    card(page, "Plus haut").focus()
    page.keyboard.press("Alt+ArrowDown")
    page.wait_for_timeout(250)
    page.keyboard.press("Control+s")
    page.wait_for_timeout(2000)
    assert item(page, "Plus haut")["place"], "precondition: the move is written in the document in the end"
    with pymupdf.open(path) as doc:
        places = [doc.xref_get_key(a.xref, "PurePDFPlace")[1] for p in doc for a in p.annots()]
    assert any(v != "null" for v in places), "the file was saved without the place shown"


# ---- what is said, what is seen ---------------------------------------------------------------

def test_the_question_at_the_end_tells_the_changes_no_takes_back(page, ui):
    """Defect: one comment added and another one changed during the presentation: « Vous avez fait une
    annotation pendant la présentation. « Non » la retire du document. » says nothing of the change, which
    « Non » takes back too. Expected: the question tells that the changes go as well."""
    opened(page, ui, "f5")
    card(page, "Plus haut").dblclick()
    page.locator(".marge-card textarea").fill(CHANGED)
    page.keyboard.press("Control+Enter")
    until(page, lambda: CHANGED in texts(page), "the text is not written")
    page.wait_for_timeout(300)
    page.locator("#e89-bar").get_by_role("button", name="Commenter").click()   # the letters are for « Remplir »
    box = page.locator(".page-slot").first.bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.7, box["y"] + box["height"] * 0.75)
    page.locator("dialog[open] textarea").fill("Posé en trop")
    page.keyboard.press("Control+Enter")
    wait_items(page, 4)
    page.wait_for_timeout(300)
    page.locator("#e89-bar").get_by_role("button", name="Quitter la présentation").click()
    page.wait_for_function(OFF)
    ask = page.get_by_role("dialog", name="Garder les annotations")
    expect(ask).to_be_visible()
    said = ask.inner_text()
    ask.get_by_role("button", name="Non").click()
    wait_items(page, 3)
    assert "Plus haut" in texts(page) and CHANGED not in texts(page), "precondition: « Non » takes the change back"
    assert "modifi" in said or "chang" in said, said


@pytest.mark.parametrize("change", ["page", "fenetre"])
def test_the_blocks_stay_in_sight_after_a_page_turned_or_a_narrower_window(page, ui, change):
    """Defect: the blocks shown, « Tourner à droite » or a window made narrower: a page that held at its zoom
    no longer gives way to the margins, and the blocks at its right go out of the page area; hiding then
    showing them puts it right. Expected: the page makes room for its blocks after such a change too."""
    in_the_window(page)
    turned = change == "page"
    page.set_viewport_size({"width": 1600 if turned else 1280, "height": 900})
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((70, 90), "Compte rendu", fontsize=16)
    ui.open_bytes(page, "compte.pdf", doc.tobytes())
    ui.wait_open(page, "compte.pdf", 1)
    for text, y in (("En haut", 100), ("En bas", 700)):
        by(page, "Nora", text, 500, y)
    wait_items(page, 2)
    page.evaluate("(z) => Editor.setZoom(z)", 1 if turned else 0.8)
    shown(page, "fenetre")
    assert page.evaluate(OUT) == 0, "precondition: all in sight before"
    if turned:
        ui.click_command(page, "Tourner à droite")
        page.wait_for_function("Editor.state.doc.pages[0].width > 800")
    else:
        page.set_viewport_size({"width": 1024, "height": 900})
    page.wait_for_timeout(1000)
    seen = page.evaluate(OUT)
    page.locator("#btn-notes-show").click()
    page.wait_for_timeout(300)
    page.locator("#btn-notes-show").click()
    page.wait_for_timeout(500)
    assert page.evaluate(OUT) == 0, "precondition: shown again, they hold"
    assert seen == 0, f"{seen} blocks out of the page area"


def test_the_other_margin_does_something_or_says_why_in_a_narrow_window(page, ui):
    """Defect: in a window of 1 024 points, both panes open, « Passer dans l'autre marge » leaves the block
    where it is and says nothing, but writes a new place in the PDF. Expected: the block moves, or the
    command is not offered, or a message tells that the window is too narrow."""
    page.set_viewport_size({"width": 1024, "height": 800})
    opened(page, ui, "fenetre")
    assert page.evaluate("innerWidth") == 1024
    before, said = card(page, "Plus haut").bounding_box(), page.locator("#messages").inner_text()
    card(page, "Plus haut").click(button="right")
    expect(page.get_by_role("menuitem", name="Modifier")).to_be_visible()
    other = page.get_by_role("menuitem", name="Passer dans l'autre marge")
    if not other.count() or other.is_disabled():
        return
    other.click()
    page.wait_for_timeout(1000)
    after = card(page, "Plus haut").bounding_box()
    done = abs(after["x"] - before["x"]) > 50 or page.locator("#messages").inner_text() != said
    assert done, f"nothing moved, nothing said, place written: {item(page, 'Plus haut')['place']}"


@pytest.mark.parametrize("how", ["Control+Enter", "Escape"])
def test_the_keyboard_stays_on_the_block_once_its_text_is_closed_in_the_presentation(page, ui, how):
    """Defect: in « Présentation », F2 on the block with the focus, then Ctrl+Entrée or Échap: the focus is
    on no element any more, and Tab starts again from the first button of the bar. Expected: the focus comes
    back to the block, as in the window of the editor."""
    opened(page, ui, "f5")
    page.keyboard.press("Shift+Tab")
    focused = "() => { const c = document.activeElement.closest('.marge-card'); return c ? c.dataset.id : null; }"
    assert page.evaluate(focused), "precondition: a block has the focus"
    page.keyboard.press("F2")
    expect(page.locator(".marge-card textarea")).to_be_focused()
    page.keyboard.type(" suite")
    page.keyboard.press(how)
    expect(page.locator(".marge-card textarea")).to_have_count(0)
    page.wait_for_timeout(600)
    assert page.evaluate(ON)
    assert page.evaluate(focused), "the focus is lost"


def test_the_colour_of_a_person_is_the_same_for_the_one_who_receives_the_file(page, ui):
    """Defect: a comment written on a passage highlighted before gets no colour of its author in the PDF: the
    block shows the usual colour of the author on his PC, and the first free one on another PC. Expected: the
    colour shown is written in the file, « pour que chacun voie la même » (recette, point 1; guide)."""
    def started_again():
        page.reload()
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")

    text = "Sur mon surlignage"
    in_the_window(page)
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    page.evaluate(SETTINGS, {"author": "Nora", "hue": "fuchsia"})   # as « Couleur de Nora » keeps it
    started_again()
    pick(page, "ventricule", "gauche")
    page.keyboard.press("Control+Shift+H")
    wait_items(page, 1)
    F.wait_layer(page)
    page.wait_for_timeout(500)
    click_word(page, "ventricule")
    page.get_by_role("menuitem", name="Commenter").click()
    page.get_by_role("dialog").locator("textarea").fill(text)
    page.keyboard.press("Control+Enter")
    until(page, lambda: text in texts(page), "the comment is not written")
    shown(page, "fenetre")
    mine = card(page, text).get_attribute("data-hue")
    assert mine == "fuchsia", "precondition: my colour on my PC"
    # another person, on her PC, reads the same document
    page.evaluate(SETTINGS, {"author": "Camille", "hue": None})
    started_again()
    expect(card(page, text)).to_be_visible()
    assert card(page, text).get_attribute("data-hue") == mine
