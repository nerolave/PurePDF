"""Step 88, point 4: the private notes by the page, and what is left of them outside the page."""

from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import expect

from fixtures import e33_pdfs as F
from fixtures.e88_pdfs import lesson_pdf
from test_e88_annoter import SECRET, add_comment, open_lesson, pane, pick, slow, tool, wait_items

TEXT = "texte-tres-secret-e88"


def make_note(page, server, ui, text=TEXT, data=None):
    open_lesson(page, server, data)
    ui.open_task(page, "Annoter")
    pick(page, "systole", "systole")
    tool(page, "Nouveau commentaire").click()
    add_comment(page, text, SECRET)
    return pane(page).locator(".annot-card")


def test_the_window_warns_beforehand_and_checks_the_password(page, server, ui):
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    pick(page, "systole", "systole")
    tool(page, "Nouveau commentaire").click()
    box = page.get_by_role("dialog")
    box.get_by_label("Commentaire", exact=True).fill(TEXT)
    expect(box.locator("#annot-warn")).to_be_hidden()
    box.get_by_label("Note privée, lisible").check()
    expect(box.locator("#annot-warn")).to_contain_text("personne ne peut le retrouver")
    first, second = box.get_by_label("Mot de passe (8"), box.get_by_label("Le même mot de passe")
    expect(first).to_be_focused()
    add = box.get_by_role("button", name="Ajouter", exact=True)
    for one, two, says in (("", "", "Saisissez le mot de passe."), ("court", "court", "trop court"),
                           (SECRET, SECRET + "x", "différents")):
        first.fill(one)
        second.fill(two)
        add.click()
        expect(box.get_by_role("alert")).to_contain_text(says)
    assert wait_items(page, 0) == []
    # given up, a private text is not proposed again
    page.keyboard.press("Escape")
    pick(page, "systole", "systole")
    tool(page, "Nouveau commentaire").click()
    expect(box.get_by_label("Commentaire", exact=True)).to_have_value("")
    expect(first).to_have_value("")


def test_lock_open_with_a_wrong_then_the_right_password(page, server, ui):
    card = make_note(page, server, ui)
    expect(card).to_contain_text("page 1, note privée")
    expect(card).to_contain_text(TEXT)
    pane(page).get_by_role("button", name="Verrouiller les notes privées").click()
    expect(card).to_contain_text("Texte verrouillé")
    assert TEXT not in page.content()
    pane(page).get_by_role("button", name="Ouvrir les notes privées").click()
    box = page.get_by_role("dialog")
    field = box.get_by_label("Mot de passe")
    field.fill("un-autre-mot")
    field.press("Enter")
    expect(box.get_by_role("alert")).to_have_text("Mot de passe incorrect.")
    field.fill(SECRET)
    field.press("Enter")
    expect(box).to_be_hidden()
    expect(card).to_contain_text(TEXT)
    # the button that opened the window is gone: the focus is on the one that took its place
    expect(pane(page).get_by_role("button", name="Verrouiller les notes privées")).to_be_focused()
    # changed, undone and done again, the text shown follows the document
    card.get_by_role("button", name="Modifier la note privée").click()
    box.get_by_label("Commentaire", exact=True).fill("autre-texte-e88")
    box.get_by_role("button", name="Modifier", exact=True).click()
    expect(card).to_contain_text("autre-texte-e88")
    page.keyboard.press("Control+z")
    expect(card).to_contain_text(TEXT)
    page.keyboard.press("Control+y")
    expect(card).to_contain_text("autre-texte-e88")


def test_the_second_note_takes_the_password_already_given(page, server, ui):
    make_note(page, server, ui)
    F.wait_layer(page)
    pick(page, "ventricule", "gauche")
    tool(page, "Nouveau commentaire").click()
    box = page.get_by_role("dialog")
    box.get_by_label("Commentaire", exact=True).fill("seconde")
    box.get_by_label("Note privée, lisible").check()
    expect(box).to_contain_text("Le mot de passe de vos notes ouvertes sera repris")
    expect(box.get_by_label("Mot de passe (8")).to_be_hidden()
    box.get_by_role("button", name="Ajouter", exact=True).click()
    expect(pane(page).locator(".annot-card")).to_have_count(2)


def test_saved_closed_and_reopened_the_note_is_shut(page, server, ui, tmp_path):
    make_note(page, server, ui)
    target = tmp_path / "garde.pdf"
    page.evaluate("path => Editor.api('/api/document/save', {json: {path}})", str(target))
    data = target.read_bytes()
    assert TEXT.encode() not in data and SECRET.encode() not in data
    page.evaluate("Editor.refresh().then(() => { Editor.closeDocument(); })")
    page.wait_for_function("!Editor.state.doc")
    assert TEXT not in page.content() and SECRET not in page.content()
    open_lesson(page, server, data)
    ui.open_task(page, "Annoter")
    expect(pane(page).locator(".annot-card")).to_contain_text("Texte verrouillé")
    pane(page).get_by_role("button", name="Ouvrir les notes privées").click()
    page.get_by_role("dialog").get_by_label("Mot de passe").fill(SECRET)
    page.keyboard.press("Enter")
    expect(pane(page).locator(".annot-card")).to_contain_text(TEXT)


def test_a_text_that_comes_back_after_the_locking_is_not_shown(page, server, ui):
    card = make_note(page, server, ui)
    pane(page).get_by_role("button", name="Verrouiller les notes privées").click()
    held = []
    page.route("**/api/annoter/private/open", lambda r: held.append(r))
    page.evaluate("document.querySelector('.annot-keys button').click()")
    box = page.get_by_role("dialog")
    box.get_by_label("Mot de passe").fill(SECRET)
    page.keyboard.press("Enter")
    page.wait_for_timeout(200)
    page.keyboard.press("Escape")
    page.evaluate("[...document.querySelectorAll('.annot-keys button')].at(-1).click()")   # lock
    held[0].continue_()
    page.wait_for_timeout(800)
    expect(card).to_contain_text("Texte verrouillé")
    assert TEXT not in page.content()


def test_neither_the_text_nor_the_password_leaves_the_page(page, server, ui, tmp_path_factory, _preferences_file):
    """No address, no console, no message, no storage, no file of the test holds them."""
    seen = []
    page.on("console", lambda m: seen.append(m.text))
    make_note(page, server, ui)
    page.wait_for_timeout(500)
    for url in page.requests:
        assert TEXT not in url and SECRET not in url
    assert not [t for t in seen if TEXT in t or SECRET in t]
    kept = page.evaluate("JSON.stringify([{...localStorage}, {...sessionStorage}, document.title, "
                         "document.getElementById('messages').textContent, document.getElementById('toast-slot').textContent, "
                         "[...document.querySelectorAll('[title]')].map(n => n.title)])")
    assert TEXT not in kept and SECRET not in kept
    assert all(i["text"] == "" and i["private"] for i in wait_items(page, 1))
    root = Path(_preferences_file).parent.parent
    for path in (p for p in root.rglob("*") if p.is_file() and os.path.getsize(p) < 50_000_000):
        data = path.read_bytes()
        assert TEXT.encode() not in data and SECRET.encode() not in data, path
    assert lesson_pdf()


def test_an_undo_is_not_refused_while_the_texts_are_read(page, server, ui):
    card = make_note(page, server, ui)
    slow(page, "/api/annoter/private/open", 2500)
    card.get_by_role("button", name="Modifier la note privée").click()
    box = page.get_by_role("dialog")
    box.get_by_label("Commentaire", exact=True).fill("autre-texte-e88")
    box.get_by_role("button", name="Modifier", exact=True).click()
    expect(card).to_contain_text("autre-texte-e88")
    page.keyboard.press("Control+z")       # the text of before is asked for, slowly
    expect(card).to_contain_text("Texte verrouillé")
    page.keyboard.press("Control+z")       # the note itself, at once
    expect(card).to_have_count(0)
