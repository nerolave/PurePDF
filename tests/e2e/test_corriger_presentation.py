"""« Corriger » (T) in the mode « Modifier » of the presentation, asked by the user on 2026-12-27: a click on a
paragraph opens it on the page, its text is changed in place, then written (a click elsewhere, Ctrl+Entrée) or
given up (Échap), without leaving the presentation. By the mouse, the keyboard, the finger, in a narrow window."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e71_glisser_au_doigt import finger_page, slide, tap  # noqa: F401
from test_e81_presentation import _enter
from test_e89_annotations import wait_items
from test_e89_barre_presentation import AWAY, OFF, ON, bar, in_the_window, key, press
from test_presentation_modes import mode, names
from test_remplir_presentation import aim, click, spot, until
from fixtures import e07_pdfs

FIRST = ("La reunion aura lieu le 12 mars dans la grande salle bleue du premier", "etage. Merci de confirmer.")
SECOND = ("Le repas est offert par notre association aux familles des eleves de", "la classe. Venez nombreux.")
A, B, BLANK = (120, 111), (120, 211), (300, 330)   # in the first paragraph, in the second one, on nothing
HINT = "document.getElementById('e81-hint').textContent"
TOOL = "Editor.presentation.tool()"
WORDS = "async (n) => (await Editor.api('/api/selection/page/' + n)).words.map((w) => w[5]).join(' ')"
REVISION = "Editor.state.doc.revision"
UNTOUCHED = " ".join(FIRST + SECOND)


def paragraphs_pdf(pages: int = 1, rotation: int = 0, **save) -> bytes:
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page(width=420, height=420)
        page.insert_text((50, 50), f"Page {n + 1}", fontsize=16)
        for top, lines in ((110, FIRST), (210, SECOND)):
            for i, line in enumerate(lines):
                page.insert_text((50, top + 13 * i), line, fontsize=10)
        page.set_rotation(rotation)
    data = doc.tobytes(**save)
    doc.close()
    return data


def start(page, ui, data: bytes | None = None, pages: int = 1, correct: bool = True) -> None:
    in_the_window(page)
    ui.open_bytes(page, "a-corriger.pdf", data or paragraphs_pdf(pages))
    ui.wait_open(page, "a-corriger.pdf", pages)
    _enter(page)
    if correct:
        key(page, "t")
        page.wait_for_function(TOOL + " === 'correct'")


def zone(page):
    return page.locator(".e07-zone")


def words(page, n=0) -> str:
    return page.evaluate(WORDS, n)


def body(page, n=0) -> str:
    """The text of page n without its title."""
    return words(page, n).split(f"Page {n + 1} ", 1)[1]


def open_at(page, place, n=0) -> None:
    click(page, *place, n)
    expect(zone(page)).to_be_focused()


def add(page, text: str) -> None:
    page.keyboard.press("Control+End")
    page.keyboard.type(text)


# ---- 1. the button ---------------------------------------------------------------------------------

def test_the_button_is_in_modifier_only_with_its_key_and_its_tooltip(page, ui):
    start(page, ui, correct=False)
    assert "Corriger" not in names(page)
    press(page, "Modifier")
    seen = names(page)
    assert seen.index("Corriger") == seen.index("Remplir") + 1
    button = bar(page).get_by_role("button", name="Corriger", exact=True)
    expect(button).to_have_attribute("title", "Corriger le texte d'un paragraphe (T)")
    expect(button).to_have_attribute("aria-keyshortcuts", "T")
    expect(button).to_have_attribute("aria-pressed", "false")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(bar(page).get_by_role("button", name="Remplir", exact=True)).to_have_attribute("aria-pressed", "false")
    assert "cliquez sur un paragraphe" in page.evaluate(HINT)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "false")
    mode(page, "Modifier")


def test_its_key_goes_from_presenter_to_modifier(page, ui):
    start(page, ui)
    mode(page, "Modifier")


# ---- 2. the mouse ------------------------------------------------------------------------------------

def test_a_paragraph_is_corrected_in_place_and_written_by_a_click_elsewhere(page, ui):
    start(page, ui)
    open_at(page, A)
    expect(page.locator(".e07-tag")).to_have_text("Paragraphe")
    box, (x, y) = zone(page).bounding_box(), spot(page, *A)
    assert box["x"] < x < box["x"] + box["width"] and box["y"] < y < box["y"] + box["height"]
    add(page, " Oui, lsrc 12 !")   # the letters and the digits that command the presentation are letters here
    click(page, *BLANK)
    expect(zone(page)).to_have_count(0)
    until(page, lambda p: "confirmer. Oui, lsrc 12 !" in body(p), True, "the correction")
    assert " ".join(SECOND) in body(page), "the other paragraph is left as it was"
    assert "Ctrl+Z" in page.evaluate(HINT)
    assert page.evaluate(ON) and page.evaluate(TOOL) == "correct"
    page.keyboard.press("ArrowRight")   # the keys are the ones of the pages again
    assert body(page).count("Oui") == 1


def test_a_click_on_another_paragraph_writes_the_first_and_opens_it(page, ui):
    start(page, ui)
    open_at(page, A)
    add(page, " Un.")
    click(page, *B)
    expect(zone(page)).to_contain_text("Venez nombreux.")
    expect(zone(page)).to_be_focused()
    add(page, " Deux.")
    page.keyboard.press("Control+Enter")
    expect(zone(page)).to_have_count(0)
    until(page, lambda p: "confirmer. Un." in body(p) and "nombreux. Deux." in body(p), True, "both corrections")


def test_a_paragraph_left_unchanged_changes_nothing(page, ui):
    start(page, ui)
    before = page.evaluate(REVISION)
    open_at(page, A)
    click(page, *BLANK)
    expect(zone(page)).to_have_count(0)
    page.wait_for_timeout(300)
    assert page.evaluate(REVISION) == before and body(page) == UNTOUCHED


def test_the_words_are_selected_and_the_caret_moved_by_the_mouse(page, ui):
    start(page, ui)
    open_at(page, A)
    box = zone(page).bounding_box()
    page.mouse.dblclick(box["x"] + 90, box["y"] + 10)
    chosen = page.evaluate("getSelection().toString().trim()")
    assert chosen and chosen in FIRST[0].split()
    page.keyboard.type("REMPLACE ")
    page.keyboard.press("Control+Enter")
    until(page, lambda p: "REMPLACE" in body(p) and body(p) != UNTOUCHED, True, "the word replaced")


@pytest.mark.parametrize("rotation", [0, 90])
def test_a_paragraph_of_another_page_opens_where_it_is_clicked(page, ui, rotation):
    start(page, ui, paragraphs_pdf(2, rotation), 2)
    place = A if not rotation else (420 - A[1], A[0])
    x, y = aim(page, *place, 1)
    page.mouse.click(x, y)
    expect(zone(page)).to_be_focused()
    box = zone(page).bounding_box()
    assert box["x"] - 4 < x < box["x"] + box["width"] + 4 and box["y"] - 4 < y < box["y"] + box["height"] + 4
    if rotation:
        return   # how a turned paragraph is written belongs to the tests of step 07
    add(page, " Page deux.")
    page.keyboard.press("Control+Enter")
    until(page, lambda p: "confirmer. Page deux." in body(p, 1), True, "the correction")
    assert body(page) == UNTOUCHED


def test_a_click_on_nothing_says_what_to_do(page, ui):
    start(page, ui)
    click(page, *BLANK)
    page.wait_for_function(f"{HINT}.includes('Cliquez sur un paragraphe')")
    expect(zone(page)).to_have_count(0)


# ---- 3. given up, refused ----------------------------------------------------------------------------

def test_escape_leaves_the_text_then_the_mode_then_the_presentation(page, ui):
    start(page, ui)
    before = page.evaluate(REVISION)
    open_at(page, A)
    add(page, " Abandon.")
    key(page, "Escape")
    expect(zone(page)).to_have_count(0)
    mode(page, "Modifier")
    assert page.evaluate(TOOL) == "correct"
    key(page, "Escape")
    mode(page, "Présenter")
    assert page.evaluate(ON) and page.evaluate(REVISION) == before and body(page) == UNTOUCHED
    key(page, "Escape")
    page.wait_for_function(OFF)


def test_a_refused_text_stays_open_with_its_reason(page, ui):
    start(page, ui)
    open_at(page, A)
    page.keyboard.press("Control+a")
    page.keyboard.press("Delete")
    page.keyboard.press("Control+Enter")
    page.wait_for_function(f"{HINT}.includes('nouveau texte est vide')")
    expect(zone(page)).to_be_focused()
    page.wait_for_timeout(4200)   # longer than a message, and than the bar, stay
    assert "nouveau texte est vide" in page.evaluate(HINT)
    assert not page.evaluate(AWAY)
    assert not page.evaluate("document.getElementById('e81-hint').classList.contains('e81-gone')")
    for name in ("Présenter", "Surligneur", "Quitter la présentation"):   # held until the text is settled
        press(page, name)
        expect(zone(page)).to_be_focused()
        mode(page, "Modifier")
        assert page.evaluate(ON) and page.evaluate(TOOL) == "correct"
    click(page, *B)
    page.wait_for_timeout(300)
    expect(zone(page)).to_have_count(1)
    expect(zone(page)).to_be_focused()
    page.keyboard.type("Reunion annulee.")
    page.wait_for_function("document.getElementById('e81-hint').classList.contains('e81-gone')")
    page.keyboard.press("Control+Enter")
    expect(zone(page)).to_have_count(0)
    # a text written goes to the end of the content of the page: the words, whatever their order
    until(page, lambda p: sorted(body(p).split()), sorted(" ".join(["Reunion annulee.", *SECOND]).split()), "the text accepted")


def test_what_was_written_is_told_in_sight_after_the_keyboard_alone(page, ui):
    start(page, ui)
    open_at(page, A)
    page.keyboard.press("Control+End")
    page.mouse.move(5, 5)
    page.wait_for_function(AWAY, timeout=8000)   # the bar went while the text was typed
    page.keyboard.type(" Un.")
    page.wait_for_function(AWAY, timeout=8000)
    page.keyboard.press("Control+Enter")
    page.wait_for_function(f"{HINT}.includes('Paragraphe corrig')")
    assert not page.evaluate(AWAY)


def test_a_refused_text_is_given_up_by_escape(page, ui):
    start(page, ui)
    open_at(page, A)
    page.keyboard.press("Control+a")
    page.keyboard.press("Delete")
    page.keyboard.press("Control+Enter")
    page.wait_for_function(f"{HINT}.includes('nouveau texte est vide')")
    key(page, "Escape")
    expect(zone(page)).to_have_count(0)
    assert page.evaluate("document.getElementById('e81-hint').classList.contains('e81-gone')")
    assert body(page) == UNTOUCHED


def test_a_scanned_page_says_where_to_go(page, ui):
    start(page, ui, e07_pdfs.scan_pdf())
    page.mouse.click(640, 300)
    page.wait_for_function(f"{HINT}.includes('scan') || {HINT}.includes('paragraphe, un titre')")
    assert "après la présentation" in page.evaluate(HINT)
    assert page.locator("dialog[open]").count() == 0
    expect(zone(page)).to_have_count(0)


def test_a_text_added_by_remplir_is_sent_back_to_it(page, ui):
    start(page, ui, correct=False)
    key(page, "e")
    page.wait_for_function(TOOL + " === 'fill'")
    click(page, 100, 330)
    page.keyboard.type("Ajout de la salle")
    page.keyboard.press("Control+Enter")
    until(page, lambda p: "Ajout" in body(p), True, "the text added")
    press(page, "Corriger")
    click(page, 110, 330)
    page.wait_for_function(f"{HINT}.includes('choisissez « Remplir »')")
    expect(zone(page)).to_have_count(0)


def test_a_file_that_forbids_it_says_so(page, ui):
    data = paragraphs_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="maitre", user_pw="",
                          permissions=pymupdf.PDF_PERM_PRINT)
    start(page, ui, data)
    page.wait_for_function(f"{HINT}.includes('restrictions de ce PDF')")
    click(page, *A)
    page.wait_for_timeout(500)
    expect(zone(page)).to_have_count(0)


# ---- 4. the pages move as before ---------------------------------------------------------------------

def test_the_drag_the_zoom_and_the_arrows_work_with_no_text_open(page, ui):
    start(page, ui, paragraphs_pdf(3), 3)
    view = "[document.getElementById('viewer').scrollLeft, document.getElementById('viewer').scrollTop]"
    zoom = page.evaluate("Editor.state.zoom")
    key(page, "+")
    key(page, "+")
    assert page.evaluate("Editor.state.zoom") > zoom
    was = page.evaluate(view)
    page.mouse.move(700, 400)
    page.mouse.down()
    page.mouse.move(600, 250, steps=6)
    page.mouse.up()
    now = page.evaluate(view)
    assert now[0] > was[0] + 50 and now[1] > was[1] + 80
    page.wait_for_timeout(400)
    expect(zone(page)).to_have_count(0)   # a page dragged opens nothing
    key(page, "0")
    assert page.evaluate("Editor.state.zoom") == pytest.approx(zoom)
    key(page, "Home")
    key(page, "ArrowRight")
    page.wait_for_function("() => Editor.presentation.page() === 1")
    key(page, "2")
    assert page.evaluate("Editor.presentation.perRow()") == 2
    assert page.evaluate(TOOL) == "correct"


def test_the_open_text_follows_the_zoom_and_the_comments(page, ui):
    start(page, ui, correct=False)
    page.evaluate("""() => Editor.api('/api/annoter/comment', {json: {text: 'Une note', point: {page: 0, x: 380, y: 300},
      author: 'Nora', revision: Editor.state.doc.revision}}).then(() => Editor.refresh())""")
    wait_items(page, 1)
    key(page, "t")
    open_at(page, A)
    add(page, " Suite.")

    def in_place():
        page.wait_for_timeout(250)
        box, (x, y) = zone(page).bounding_box(), spot(page, 50, 100)
        assert abs(box["x"] - x) < 8 and abs(box["y"] - y) < 12, (box, x, y)
    in_place()
    x, y = spot(page, *A)
    page.mouse.move(x, y)
    page.keyboard.down("Control")
    page.mouse.wheel(0, -200)
    page.keyboard.up("Control")
    in_place()
    page.evaluate("Editor.presentation.margins.want(true)")
    in_place()
    page.set_viewport_size({"width": 900, "height": 700})
    in_place()
    expect(zone(page)).to_contain_text("Suite.")


def test_the_arrows_stay_in_the_text_and_no_command_runs(page, ui):
    start(page, ui, paragraphs_pdf(3), 3)
    calls = []
    page.on("request", lambda r: calls.append(r.url) if "/save" in r.url or "/print" in r.url else None)
    open_at(page, A)
    for name in ("Control+s", "Control+p", "F5", "ArrowLeft", "Home", "PageDown"):
        page.keyboard.press(name)
    expect(zone(page)).to_be_focused()
    assert page.evaluate(ON) and page.evaluate("Editor.presentation.page()") == 0 and not calls


def test_a_bubble_opens_its_comment(page, ui):
    start(page, ui, correct=False)
    page.evaluate("""() => Editor.api('/api/annoter/comment', {json: {text: 'Une note', point: {page: 0, x: 300, y: 300},
      author: 'Nora', revision: Editor.state.doc.revision}}).then(() => Editor.refresh())""")
    wait_items(page, 1)
    key(page, "t")
    page.locator(".annot-pin:not(.annot-margin)").first.click()
    expect(page.locator(".marge-card.is-on")).to_contain_text("Une note")
    expect(zone(page)).to_have_count(0)


# ---- 5. taken back, kept -------------------------------------------------------------------------------

def test_ctrl_z_takes_the_corrections_back_and_nothing_older(page, ui):
    in_the_window(page)
    ui.open_bytes(page, "a-corriger.pdf", paragraphs_pdf())
    ui.wait_open(page, "a-corriger.pdf", 1)
    page.evaluate("""async () => { await Editor.api('/api/annoter/comment', {json: {text: 'Avant', point: {page: 0, x: 380, y: 300},
      author: 'Nora', revision: Editor.state.doc.revision}}); await Editor.refresh(); }""")
    _enter(page)
    key(page, "t")
    for place, text in ((A, " Un."), (B, " Deux.")):
        open_at(page, place)
        add(page, text)
        page.keyboard.press("Control+Enter")
        until(page, lambda p, t=text: t.strip() in body(p), True, text)
    page.keyboard.press("Control+z")
    until(page, lambda p: "Deux." in body(p), False, "the second one taken back")
    assert "Un." in body(page)
    for _ in range(3):
        key(page, "Control+z")
        page.wait_for_timeout(200)
    assert body(page) == UNTOUCHED
    wait_items(page, 1)


def test_ctrl_z_in_the_open_text_takes_the_typing_back(page, ui):
    start(page, ui)
    before = page.evaluate(REVISION)
    open_at(page, A)
    add(page, " Faux")
    page.keyboard.press("Control+z")
    expect(zone(page)).not_to_contain_text("Faux")
    expect(zone(page)).to_be_focused()
    assert page.evaluate(REVISION) == before


def test_a_correction_is_kept_without_a_question_and_the_editor_comes_back(page, ui):
    in_the_window(page)
    ui.open_bytes(page, "a-corriger.pdf", paragraphs_pdf())
    ui.wait_open(page, "a-corriger.pdf", 1)
    ui.open_task(page, "Corriger")
    page.locator("#tool-richtext-line").click()
    shown = "[Editor.currentTask(), document.getElementById('app-frame').dataset.volet, window.RichTextZone.mode()]"
    before = page.evaluate(shown)
    assert before[2] == "ligne"
    _enter(page)
    key(page, "t")
    open_at(page, A)   # the whole paragraph, whatever the tool of the editor
    expect(zone(page)).to_contain_text(FIRST[1])
    add(page, " Garde.")
    page.keyboard.press("Control+Enter")
    expect(zone(page)).to_have_count(0)
    for _ in range(2):
        key(page, "Escape")
    page.wait_for_function(OFF)
    page.wait_for_timeout(600)
    assert page.locator("dialog[open]").count() == 0
    assert "confirmer. Garde." in body(page)
    assert page.evaluate(shown) == before


@pytest.mark.parametrize("way", ["Présenter", "Quitter la présentation"])
def test_a_button_of_the_bar_writes_the_text_first(page, ui, way):
    start(page, ui)
    open_at(page, A)
    add(page, " Ecrit.")
    press(page, way)
    if way == "Présenter":
        page.wait_for_function("!Editor.presentation.editing()")
    else:
        page.wait_for_function(OFF)
    expect(zone(page)).to_have_count(0)
    until(page, lambda p: "confirmer. Ecrit." in body(p), True, "the correction")


def test_what_is_typed_is_written_when_the_mode_ends_under_it(page, ui):
    start(page, ui)
    open_at(page, A)
    add(page, " Fin.")
    page.evaluate("Editor.presentation.leave()")
    page.wait_for_function(OFF)
    until(page, lambda p: "confirmer. Fin." in body(p), True, "the correction")
    expect(zone(page)).to_have_count(0)


def test_presenter_still_changes_nothing(page, ui):
    start(page, ui)
    press(page, "Présenter")
    before = page.evaluate(REVISION)
    for place in (A, B):
        click(page, *place)
    page.mouse.dblclick(*spot(page, *A))
    page.wait_for_timeout(500)
    expect(zone(page)).to_have_count(0)
    page.keyboard.type("bonjou")
    assert page.evaluate(REVISION) == before and body(page) == UNTOUCHED


# ---- 6. the keyboard alone -------------------------------------------------------------------------------

def test_a_paragraph_is_chosen_opened_and_written_by_the_keyboard_alone(page, ui):
    start(page, ui)
    for name in ("Alt+ArrowRight", "Alt+ArrowDown"):   # the title, then the first line below it
        key(page, name)
    key(page, "Enter")
    expect(zone(page)).to_be_focused()
    expect(zone(page)).to_contain_text(FIRST[1])
    add(page, " Clavier.")
    page.keyboard.press("Control+Enter")
    until(page, lambda p: "confirmer. Clavier." in body(p), True, "the correction")


def test_tab_writes_the_text_and_goes_to_the_bar(page, ui):
    start(page, ui)
    open_at(page, A)
    add(page, " Tab.")
    key(page, "Tab")
    until(page, lambda p: "confirmer. Tab." in body(p), True, "the correction")
    expect(bar(page).get_by_role("button", name="Présenter", exact=True)).to_be_focused()


def test_the_letters_typed_with_nothing_open_run_no_command(page, ui):
    start(page, ui)
    page.keyboard.type("Camille")
    assert page.evaluate(TOOL) == "correct"
    assert "Cliquez d'abord" in page.evaluate(HINT)


def test_the_letters_typed_before_the_text_opens_are_kept(page, ui):
    start(page, ui)

    def late(route):
        page.wait_for_timeout(500)
        route.continue_()
    page.route("**/api/richtext/analyze", late)
    click(page, *A)
    page.keyboard.type(" lsvx")
    page.keyboard.press("Backspace")
    expect(zone(page)).to_contain_text("confirmer. lsv")
    assert page.evaluate(TOOL) == "correct"
    key(page, "Escape")
    click(page, *B)
    page.keyboard.press("Escape")   # given up before it opens
    page.wait_for_timeout(900)
    page.unroute("**/api/richtext/analyze")
    expect(zone(page)).to_have_count(0)
    mode(page, "Modifier")


# ---- 7. the finger, the narrow window ----------------------------------------------------------------------

def test_by_the_finger(finger_page, ui):  # noqa: F811
    page = finger_page
    start(page, ui, paragraphs_pdf(2), 2, correct=False)
    for name in ("Modifier", "Corriger"):
        box = bar(page).get_by_role("button", name=name, exact=True).bounding_box()
        tap(page, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_function(TOOL + " === 'correct'")
    tap(page, *aim(page, *A))
    expect(zone(page)).to_be_focused()
    add(page, " Doigt.")
    tap(page, *aim(page, *BLANK))
    expect(zone(page)).to_have_count(0)
    until(page, lambda p: "confirmer. Doigt." in body(p), True, "the correction")
    # a finger that slides scrolls the page, and opens nothing
    x, y = aim(page, *B)
    top = page.evaluate("document.getElementById('viewer').scrollTop")
    slide(page, (x, y), (x, y - 200))
    page.wait_for_timeout(400)
    assert page.evaluate("document.getElementById('viewer').scrollTop") > top + 50
    expect(zone(page)).to_have_count(0)


@pytest.mark.parametrize("width", [860, 1024, 1280])
def test_the_bar_of_modifier_holds_on_one_row(page, ui, width):
    start(page, ui, paragraphs_pdf(12), 12)
    page.set_viewport_size({"width": width, "height": 720})
    page.wait_for_timeout(250)
    key(page, "2")
    assert page.locator("#e89-bar").bounding_box()["height"] < 60


def test_a_narrow_window_corrects_too(page, ui):
    start(page, ui, correct=False)
    page.set_viewport_size({"width": 420, "height": 640})
    page.wait_for_timeout(250)
    press(page, "Modifier")
    press(page, "Corriger")
    box = page.locator("#e89-bar").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 420
    open_at(page, A)
    seen = zone(page).bounding_box()
    assert seen["x"] >= 0 and seen["x"] + seen["width"] <= 420
    add(page, " Etroit.")
    click(page, *BLANK)
    until(page, lambda p: "confirmer. Etroit." in body(p), True, "the correction")


# ---- 8. the guide ----------------------------------------------------------------------------------------------

def test_the_guide_tells_the_correction():
    guide = (Path(__file__).resolve().parents[2] / "docs" / "guide.md").read_text(encoding="utf-8")
    part = guide.split("### Le mode « Présentation »", 1)[1].split("\n### ", 1)[0]
    assert "**Corriger un paragraphe pendant la présentation.**" in part
    row = next(line for line in part.splitlines() if line.startswith("| « Corriger » |"))
    assert row.rstrip().endswith("| T |")
