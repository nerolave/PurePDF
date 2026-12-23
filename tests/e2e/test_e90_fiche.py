"""Step 90: the pane « Fiche », as a user has it: what it lists, its order, its copy, its files."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from bandeaux import close_banners
from fixtures import e33_pdfs as F
from fixtures import e90_pdfs
from test_e71_glisser_au_doigt import centre, finger_page, slide, tap  # noqa: F401
from test_e84_proposition import quick_ocr  # noqa: F401
from test_e88_annoter import pick

FIRST = "Ventricule gauche envoie le sang dans l'aorte"
SECOND = "Systole est la contraction du muscle"
THIRD = "Valve mitrale est à gauche, peut-être la plus connue"
LAST = "Plasma transporte les globules"


def fiche(page):
    return page.locator("#panel-fiche")


def button(page, name):
    return fiche(page).get_by_role("button", name=name, exact=True)


def open_fiche(page, server, ui, data=None, pages=2, name="cours.pdf"):
    F.open_pdf(page, server, data or e90_pdfs.lesson(), name, pages)
    ui.open_task(page, "Annoter")
    page.locator("#tool-fiche").click()
    expect(fiche(page)).to_be_visible()
    expect(page.locator("#panel-annoter")).to_be_hidden()


def texts(page) -> list[str]:
    return fiche(page).locator(".fiche-text").all_text_contents()


def expect_texts(page, wanted):
    expect(fiche(page).locator(".fiche-text")).to_have_text(wanted)


def titles(page) -> list[str]:
    return fiche(page).locator("h3").all_text_contents()


def card(page, text):
    return fiche(page).locator(".fiche-card").filter(has_text=text)


def grip(page, text):
    return card(page, text).locator(".fiche-grip")


# ---- points 1 to 3 ----------------------------------------------------------------------------

def test_the_passages_by_title_then_by_colour(page, server, ui):
    open_fiche(page, server, ui)
    expect_texts(page, [FIRST, SECOND, THIRD, LAST])
    assert titles(page) == ["Le rythme", "Les valves", "Le sang"]
    expect(fiche(page).locator(".ph p")).to_have_text("4 passages surlignés")
    assert fiche(page).locator(".fiche-where").all_text_contents() == [
        "page 1, à retenir", "page 1, définition", "page 1, à revoir", "page 2, à retenir"]
    expect(card(page, SECOND).locator(".fiche-said")).to_have_text("Voir le schéma")
    button(page, "Par couleur").click()
    expect(button(page, "Par couleur")).to_have_attribute("aria-pressed", "true")
    assert titles(page) == ["À retenir", "Définition", "À revoir"]
    expect_texts(page, [FIRST, LAST, SECOND, THIRD])


def test_the_pane_follows_the_marks_and_the_names(page, server, ui):
    open_fiche(page, server, ui, e90_pdfs.lesson(marked=False))
    expect(fiche(page).locator(".ph p")).to_have_text("Aucun passage surligné")
    button(page, "Surligner un passage").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    expect(fiche(page)).to_be_visible()
    pick(page, "ventricule", "gauche")
    expect_texts(page, ["Ventricule gauche"])
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    expect_texts(page, [])
    page.keyboard.press("Control+y")
    expect_texts(page, ["Ventricule gauche"])
    button(page, "Commentaires").click()
    expect(page.locator("#panel-annoter")).to_be_visible()
    expect(page.locator("#tool-fiche")).to_be_focused()
    page.get_by_text("Couleurs et auteur").click()
    page.locator("#annot-name-yellow").fill("Examen")
    page.locator("#annot-name-yellow").press("Tab")
    page.locator("#tool-fiche").click()
    expect(fiche(page).locator(".fiche-where")).to_have_text("page 1, Examen")


def test_a_text_of_the_file_is_never_html(page, server, ui):
    open_fiche(page, server, ui, e90_pdfs.hostile(), 1)
    expect(fiche(page).locator(".fiche-text").first).to_have_text(e90_pdfs.HOSTILE)
    assert fiche(page).locator("img, script, .fiche-list b").count() == 0
    assert page.locator("body > img, img[src=x]").count() == 0


# ---- point 4 ----------------------------------------------------------------------------------

def test_a_click_leads_to_the_passage(page, server, ui):
    open_fiche(page, server, ui)
    card(page, LAST).locator(".fiche-go").click()
    expect(page.locator(".annot-flash")).to_be_visible()
    page.wait_for_function("Editor.state.page === 1")
    ring = page.locator(".annot-flash").bounding_box()
    word = F.words(page, 1).filter(has_text="plasma").first.bounding_box()
    assert abs(ring["x"] - word["x"]) < 12 and abs(ring["y"] - word["y"]) < 12


def test_the_order_by_the_keyboard_and_back(page, server, ui):
    open_fiche(page, server, ui)
    expect(button(page, "Rétablir l'ordre")).to_be_hidden()
    grip(page, SECOND).focus()
    page.keyboard.press("ArrowUp")
    expect_texts(page, [SECOND, FIRST, THIRD, LAST])
    expect(grip(page, SECOND)).to_be_focused()
    expect(page.locator("#fiche-live")).to_have_text("Passage déplacé\u00a0: 1 sur 2.")
    page.keyboard.press("ArrowUp")
    expect(page.locator("#fiche-live")).to_have_text("Premier passage de ce groupe.")
    # each arrangement holds its own order; a passage alone in its group has no grip
    button(page, "Par couleur").click()
    expect_texts(page, [FIRST, LAST, SECOND, THIRD])
    assert grip(page, THIRD).count() == 0
    button(page, "Par titre").click()
    expect_texts(page, [SECOND, FIRST, THIRD, LAST])
    # it stays through a visit to the comments and an undo
    button(page, "Commentaires").click()
    page.locator("#tool-fiche").click()
    expect_texts(page, [SECOND, FIRST, THIRD, LAST])
    button(page, "Rétablir l'ordre").click()
    expect_texts(page, [FIRST, SECOND, THIRD, LAST])
    expect(button(page, "Rétablir l'ordre")).to_be_hidden()


def drag(page, start, end, release=True):
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0], (start[1] + end[1]) / 2, steps=4)
    page.mouse.move(*end, steps=4)
    if release:
        page.mouse.up()


def test_the_order_by_the_mouse(page, server, ui):
    open_fiche(page, server, ui)
    start = centre(grip(page, FIRST).bounding_box())
    below = card(page, SECOND).bounding_box()
    end = (start[0], below["y"] + below["height"] - 4)
    drag(page, start, end, release=False)
    expect(card(page, SECOND)).to_have_class("fiche-card fiche-after")
    page.keyboard.press("Escape")
    page.mouse.up()
    expect_texts(page, [FIRST, SECOND, THIRD, LAST])
    drag(page, start, end)
    expect_texts(page, [SECOND, FIRST, THIRD, LAST])
    assert fiche(page).locator(".fiche-before, .fiche-after, .is-moving").count() == 0


def test_a_passage_set_aside_keeps_its_mark(page, server, ui):
    open_fiche(page, server, ui)
    card(page, FIRST).locator(".fiche-x").click()
    expect_texts(page, [SECOND, THIRD, LAST])
    expect(card(page, SECOND).locator(".fiche-x")).to_be_focused()
    expect(fiche(page).locator(".ph p")).to_have_text("4 passages surlignés, 1 écarté")
    assert page.evaluate("Editor.annoter.items().filter(i => i.kind === 'highlight').length") == 4
    button(page, "Par couleur").click()
    expect_texts(page, [LAST, SECOND, THIRD])
    for text in (LAST, SECOND, THIRD):
        card(page, text).locator(".fiche-x").click()
    expect(fiche(page).get_by_text("Tous les passages sont écartés")).to_be_visible()
    expect(button(page, "Copier la fiche")).to_be_hidden()
    expect(button(page, "Rétablir l'ordre")).to_be_focused()
    page.keyboard.press("Enter")
    expect_texts(page, [FIRST, LAST, SECOND, THIRD])


def test_a_double_click_sets_one_passage_aside(page, server, ui):
    open_fiche(page, server, ui)
    card(page, FIRST).locator(".fiche-x").dblclick()
    expect_texts(page, [SECOND, THIRD, LAST])


# ---- points 5 and 6 -----------------------------------------------------------------------------

def test_the_copy_holds_the_formatted_text_and_the_plain_one(page, server, ui):
    open_fiche(page, server, ui)
    grip(page, SECOND).press("ArrowUp")
    card(page, THIRD).locator(".fiche-x").click()
    F.clear_clipboard(page)
    button(page, "Copier la fiche").click()
    got = F.read_clipboard(page, "text/html")
    assert got["text/plain"].split("\n")[:6] == [
        "Fiche de révision\u00a0: cours", "", "Le rythme", f"• {SECOND} (page 1, définition)",
        "  Commentaire\u00a0: Voir le schéma", f"• {FIRST} (page 1, à retenir)"]
    assert "Les valves" not in got["text/plain"]
    assert got["text/html"].index(SECOND) < got["text/html"].index("Ventricule gauche")
    assert "<h2>Le rythme</h2>" in got["text/html"] and "<li>" in got["text/html"]
    expect(page.locator("#messages")).to_contain_text("Fiche copiée, 3 passages")


@pytest.mark.parametrize("words,ext", [("Markdown (.md)", "md"), ("Word (.docx)", "docx"), ("PDF (.pdf)", "pdf")])
def test_the_export_asks_before_it_replaces(page, server, ui, tmp_path, words, ext):
    open_fiche(page, server, ui)
    target = tmp_path / f"ma fiche.{ext}"
    target.write_bytes(b"ancien")
    answers = []

    def answer(dialog):
        answers.append(dialog.message)
        dialog.accept() if len(answers) > 1 else dialog.dismiss()

    page.on("dialog", answer)
    for turn in range(2):
        button(page, "Exporter").click()
        page.get_by_role("menuitem", name=words).click()
        field = page.locator("#save-input")
        expect(field).to_have_value(f"cours_fiche.{ext}")
        field.fill(str(target))
        field.press("Enter")
        expect(page.locator("#messages")).to_contain_text("Opération annulée." if not turn else "Fiche exportée\u00a0: ")
        assert (target.read_bytes() == b"ancien") is (turn == 0)
    assert len(answers) == 2 and "existe déjà. Le remplacer" in answers[0]


# ---- point 7 --------------------------------------------------------------------------------------

def test_a_scan_proposes_its_reading(quick_ocr, make_page, server, ui):  # noqa: F811
    page = make_page(server)
    open_scan(page, server, ui, e90_pdfs.scan())
    expect(fiche(page).get_by_text("Ce document est un scan sans texte")).to_be_visible()
    expect(button(page, "Surligner un passage")).to_be_hidden()
    button(page, "Reconnaître le texte").click()
    expect(button(page, "Surligner un passage")).to_be_visible(timeout=60_000)


def open_scan(page, server, ui, data):
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "scan.pdf", "mimeType": "application/pdf", "buffer": data}])
    expect(page.locator("#doc-name")).to_have_text("scan.pdf")
    ui.open_task(page, "Annoter")
    page.locator("#tool-fiche").click()


def test_the_highlighter_from_the_keyboard(page, server, ui):
    open_fiche(page, server, ui, e90_pdfs.lesson(marked=False))
    button(page, "Surligner un passage").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#tool-pill")).to_be_visible()
    expect(page.locator("#viewer")).to_be_focused()


# ---- another document, the finger, a narrow window, the captures ------------------------------------

def test_another_document_starts_afresh(page, server, ui):
    open_fiche(page, server, ui)
    card(page, FIRST).locator(".fiche-x").click()
    F.open_pdf(page, server, e90_pdfs.lesson(), "autre.pdf", 2)
    if not fiche(page).is_visible():
        ui.open_task(page, "Annoter")
        page.locator("#tool-fiche").click()
    expect_texts(page, [FIRST, SECOND, THIRD, LAST])
    expect(button(page, "Rétablir l'ordre")).to_be_hidden()


def test_a_finger_leads_and_moves(finger_page, server, ui):  # noqa: F811
    page = finger_page
    open_fiche(page, server, ui)
    # the tap first: Chromium at times keeps the click of a tap that follows a slide of the test
    tap(page, *centre(card(page, LAST).locator(".fiche-go").bounding_box()))
    page.wait_for_function("Editor.state.page === 1")
    a, b = grip(page, FIRST).bounding_box(), card(page, SECOND).bounding_box()
    assert a["width"] >= 40 and a["height"] >= 40
    slide(page, centre(a), (a["x"] + 5, b["y"] + b["height"] - 4))
    expect_texts(page, [SECOND, FIRST, THIRD, LAST])


@pytest.mark.parametrize("width,height", [(640, 480), (960, 600)])
def test_a_narrow_window_cuts_nothing(page, server, ui, width, height):
    page.set_viewport_size({"width": width, "height": height})
    open_fiche(page, server, ui)
    expect_texts(page, [FIRST, SECOND, THIRD, LAST])
    assert page.evaluate("""() => { const p = document.querySelector('#panel-fiche');
        return [...p.querySelectorAll('*')].filter(n => n.scrollWidth > n.clientWidth + 1 && n.clientWidth && !n.closest('.sr-only') && !n.matches('.fiche')).map(n => n.className); }""") == []
    button(page, "Exporter").click()
    menu = page.get_by_role("menu", name="Exporter la fiche").bounding_box()
    assert menu["x"] >= 0 and menu["x"] + menu["width"] <= width and menu["y"] + menu["height"] <= height


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_captures(page, server, ui, tmp_path, theme):
    where = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    where.mkdir(parents=True, exist_ok=True)
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)

    def shot(name):
        close_banners(page)
        page.mouse.move(600, 5)
        page.screenshot(path=str(where / f"{name}-{theme}.png"))

    open_fiche(page, server, ui)
    button(page, "Commentaires").click()
    shot("commentaires")
    page.locator("#tool-fiche").click()
    expect_texts(page, [FIRST, SECOND, THIRD, LAST])
    shot("par-titre")
    grip(page, SECOND).press("ArrowUp")
    card(page, THIRD).locator(".fiche-x").click()
    button(page, "Par couleur").click()
    button(page, "Exporter").click()
    shot("par-couleur-exporter")
    page.keyboard.press("Escape")
    F.open_pdf(page, server, e90_pdfs.lesson(marked=False), "autre.pdf", 2)
    if not fiche(page).is_visible():
        ui.open_task(page, "Annoter")
        page.locator("#tool-fiche").click()
    expect(button(page, "Surligner un passage")).to_be_visible()
    shot("vide")
