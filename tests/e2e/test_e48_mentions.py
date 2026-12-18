"""Step 48, « Mes mentions », from the page (Chromium): under « Texte », the text button « Mes
mentions » opens a drawer in the panel (the list the user keeps, « Date du jour », « Fait à …,
le … »). A mention clicked is armed: the next click on the page lays an ordinary case of
« Texte » filled with it, moved, edited, validated or cancelled as any case; Échap lets go of
it. The date is the one of the click that lays it. Mentions are added, changed, moved up and
down, deleted, kept in mentions.json; no notification quotes one. The style kept of « Texte »
is tested by test_e48_style_et_image.py.

The store is the folder of the preferences of the test (fixture _preferences_file).
"""

from __future__ import annotations

import datetime
import json

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs

BLOCK = ".e03-text"
FORMAT = '#side [role=toolbar][aria-label="Mise en forme du texte"]'


def _open(page, ui):
    ui.open_bytes(page, "mentions.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "mentions.pdf", 3)


def _click_page(page, fx=0.25, fy=0.3):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)


def _drawer(page, ui):
    ui.open_task(page, "Ajouter")
    page.locator("#side").get_by_role("button", name="Mes mentions", exact=True).click()
    expect(page.locator("#panel-slot-title")).to_have_text("Mes mentions")
    return page.locator("#panel-slot")


def _add(drawer, text):
    drawer.get_by_label("Nouvelle mention").fill(text)
    drawer.get_by_role("button", name="Ajouter", exact=True).click()
    expect(drawer.get_by_role("button", name=text, exact=True)).to_be_visible()


def _validate(page):
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def _reload(page):
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    page.wait_for_function("!!Editor.state.doc && !!document.getElementById('mm-open')")


def test_button_is_a_text_button_without_icon_and_needs_a_document(page, ui):
    ui.open_task(page, "Ajouter")
    button = page.locator("#side").get_by_role("button", name="Mes mentions", exact=True)
    expect(button).to_be_disabled()
    assert button.locator("svg").count() == 0
    _open(page, ui)
    expect(button).to_be_enabled()
    # just under the command « Texte »
    assert page.evaluate("document.getElementById('tool-text').nextElementSibling.id") == "mm-open"


def test_mention_added_armed_laid_as_a_case_of_texte_and_written(page, ui, _preferences_file, tmp_path):
    _open(page, ui)
    drawer = _drawer(page, ui)
    _add(drawer, "Lu et approuvé")
    stored = json.loads((_preferences_file.parent / "mentions.json").read_text(encoding="utf-8"))
    assert [m["text"] for m in stored["mentions"]] == ["Lu et approuvé"]

    pick = drawer.get_by_role("button", name="Lu et approuvé", exact=True)
    pick.click()
    expect(pick).to_have_attribute("aria-pressed", "true")
    expect(ui.command(page, "Texte")).to_have_attribute("aria-pressed", "true")  # the tool itself is armed
    expect(page.locator(BLOCK)).to_have_count(0)  # nothing on the page before the click
    _click_page(page)
    area = page.get_by_label("Texte à ajouter")
    expect(area).to_have_text("Lu et approuvé")
    expect(page.locator(BLOCK)).to_have_count(1)
    assert page.evaluate("Editor.state.doc.can_undo") is False  # a pending case: nothing written yet
    # an ordinary case: its formatting in the panel, its text still edited before « Valider »
    expect(page.locator(FORMAT)).to_be_visible()
    area.press("End")
    page.keyboard.type(", bon pour accord")
    expect(area).to_have_text("Lu et approuvé, bon pour accord")
    _validate(page)
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout de texte"

    # the mention is laid once: the next click lays an empty case, as « Texte » does
    _click_page(page, 0.25, 0.6)
    expect(page.get_by_label("Texte à ajouter")).to_have_text("")
    page.keyboard.press("Escape")
    expect(page.locator(BLOCK)).to_have_count(0)

    target = tmp_path / "mention.pdf"
    _save_as(page, target)
    assert "Lu et approuvé, bon pour accord" in pymupdf.open(target)[0].get_text()


def test_date_of_the_day_and_fait_a_with_the_place_set_once(page, ui, _preferences_file, tmp_path):
    _open(page, ui)
    drawer = _drawer(page, ui)
    today = datetime.date.today().strftime("%d/%m/%Y")
    fait = drawer.get_by_role("button", name="Fait à …, le …")
    fait.click()  # no place yet: nothing armed, the field of the place asked for
    expect(page.locator(".message.warning").last).to_contain_text("Indiquez d'abord le lieu")
    expect(drawer.get_by_label("Lieu, pour « Fait à …, le … »")).to_be_focused()
    assert page.evaluate("window.EditorTexte.armed()") is None
    page.keyboard.type("Besançon")
    page.keyboard.press("Enter")
    expect(fait).to_contain_text(f"Fait à Besançon, le {today}")
    fait.click()
    _click_page(page)
    expect(page.get_by_label("Texte à ajouter")).to_have_text(f"Fait à Besançon, le {today}")
    _validate(page)

    drawer = _drawer(page, ui)
    drawer.get_by_role("button", name="Date du jour").click()
    _click_page(page, 0.25, 0.6)
    expect(page.get_by_label("Texte à ajouter")).to_have_text(today)
    _validate(page)
    target = tmp_path / "date.pdf"
    _save_as(page, target)
    text = pymupdf.open(target)[0].get_text()
    assert f"Fait à Besançon, le {today}" in text and text.count(today) == 2

    _reload(page)  # the place is set once
    drawer = _drawer(page, ui)
    expect(drawer.get_by_role("button", name="Fait à …, le …")).to_contain_text(f"Fait à Besançon, le {today}")


def test_escape_lets_go_of_the_mention_and_cancel_writes_nothing(page, ui):
    _open(page, ui)
    drawer = _drawer(page, ui)
    _add(drawer, "Bon pour accord")
    pick = drawer.get_by_role("button", name="Bon pour accord", exact=True)
    pick.click()
    assert page.evaluate("window.EditorTexte.armed()") == "Bon pour accord"
    page.keyboard.press("Escape")
    assert page.evaluate("window.EditorTexte.armed()") is None
    expect(pick).to_have_attribute("aria-pressed", "false")
    expect(ui.command(page, "Texte")).to_have_attribute("aria-pressed", "false")
    _click_page(page)
    expect(page.locator(BLOCK)).to_have_count(0)

    drawer = _drawer(page, ui)
    drawer.get_by_role("button", name="Bon pour accord", exact=True).click()
    _click_page(page)
    expect(page.get_by_label("Texte à ajouter")).to_have_text("Bon pour accord")
    page.locator(FORMAT).get_by_role("button", name="Annuler", exact=True).click()
    expect(page.locator(BLOCK)).to_have_count(0)
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_mentions_changed_moved_deleted_and_kept_after_reload(page, ui, _preferences_file):
    _open(page, ui)
    drawer = _drawer(page, ui)
    for text in ("Lu et approuvé", "Bon pour accord"):
        _add(drawer, text)
    drawer.get_by_role("button", name="Modifier la mention « Bon pour accord »").click()
    field = drawer.get_by_label("Texte de la mention")
    field.fill("Bon pour accord et signature")
    field.press("Enter")
    expect(drawer.get_by_role("button", name="Bon pour accord et signature", exact=True)).to_be_visible()
    drawer.get_by_role("button", name="Monter la mention « Bon pour accord et signature »").click()
    expect(drawer.locator(".mm-list li[data-id] .mm-pick")).to_have_text(
        ["Bon pour accord et signature", "Lu et approuvé"])
    _reload(page)
    drawer = _drawer(page, ui)
    expect(drawer.locator(".mm-list li[data-id] .mm-pick")).to_have_text(
        ["Bon pour accord et signature", "Lu et approuvé"])
    drawer.get_by_role("button", name="Supprimer la mention « Lu et approuvé »").click()
    expect(drawer.locator(".mm-list li[data-id] .mm-pick")).to_have_text(["Bon pour accord et signature"])
    stored = json.loads((_preferences_file.parent / "mentions.json").read_text(encoding="utf-8"))
    assert [m["text"] for m in stored["mentions"]] == ["Bon pour accord et signature"]


def test_the_date_is_the_one_of_the_click_that_lays_it(page, ui):
    _open(page, ui)
    drawer = _drawer(page, ui)
    drawer.get_by_role("button", name="Date du jour").click()
    # the clock of the PC moves on (midnight passed) between the click in the drawer and the laying
    page.evaluate("""() => { const Real = Date;
      window.Date = class extends Real { constructor(...a) { super(...(a.length ? a : [2031, 0, 2, 9, 0])); } }; }""")
    _click_page(page)
    expect(page.get_by_label("Texte à ajouter")).to_have_text("02/01/2031")


def test_a_mention_laid_is_moved_before_valider_like_a_case(page, ui, tmp_path):
    _open(page, ui)
    drawer = _drawer(page, ui)
    _add(drawer, "Bon pour accord")
    drawer.get_by_role("button", name="Bon pour accord", exact=True).click()
    _click_page(page, 0.2, 0.2)
    case = page.locator(BLOCK)
    before = case.bounding_box()
    grip = case.locator(".e03-grip").bounding_box()
    page.mouse.move(grip["x"] + 5, grip["y"] + 5)
    page.mouse.down()
    page.mouse.move(grip["x"] + 125, grip["y"] + 85, steps=6)
    page.mouse.up()
    after = case.bounding_box()
    assert after["x"] - before["x"] > 100 and after["y"] - before["y"] > 60
    _validate(page)
    target = tmp_path / "deplace.pdf"
    _save_as(page, target)
    words = [w for w in pymupdf.open(target)[0].get_text("words") if w[4] == "Bon"]
    assert words and words[0][0] > 0.2 * 595 + 40, words


def test_mentions_move_down_and_no_notification_quotes_one(page, ui, _preferences_file):
    _open(page, ui)
    drawer = _drawer(page, ui)
    iban = "FR76 3000 6000 0112 3456 7890 189"
    for text in (iban, "Lu et approuvé"):
        _add(drawer, text)
    names = drawer.locator(".mm-list li[data-id] .mm-pick")
    # the first has no « Monter », the last no « Descendre »
    expect(drawer.get_by_role("button", name="Monter la mention « " + iban + " »")).to_have_count(0)
    expect(drawer.get_by_role("button", name="Descendre la mention « Lu et approuvé »")).to_have_count(0)
    drawer.get_by_role("button", name="Descendre la mention « " + iban + " »").click()
    expect(names).to_have_text(["Lu et approuvé", iban])
    stored = json.loads((_preferences_file.parent / "mentions.json").read_text(encoding="utf-8"))
    assert [m["text"] for m in stored["mentions"]] == ["Lu et approuvé", iban]
    # a refusal (too long) and the gestures above: no message carries the IBAN
    drawer.get_by_label("Nouvelle mention").evaluate("(e) => e.removeAttribute('maxlength')")
    drawer.get_by_label("Nouvelle mention").fill(iban + " " + "x" * 200)
    drawer.get_by_role("button", name="Ajouter", exact=True).click()
    expect(page.locator(".message.error").last).to_contain_text("200 caractères au plus")
    drawer.get_by_role("button", name="Supprimer la mention « " + iban + " »").click()
    expect(names).to_have_text(["Lu et approuvé"])
    for text in page.locator(".message").all_inner_texts():
        assert "FR76" not in text and "3456" not in text, text


def test_a_damaged_mentions_file_opens_an_empty_drawer_and_texte_still_works(page, ui, _preferences_file):
    folder = _preferences_file.parent
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "mentions.json").write_bytes(b"{\x00broken")
    (folder / "preferences.json").write_bytes(b"[[[")
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    _open(page, ui)
    drawer = _drawer(page, ui)
    expect(drawer.locator(".mm-list li[data-id]")).to_have_count(0)
    expect(drawer.get_by_role("button", name="Date du jour")).to_be_visible()
    _add(drawer, "Lu et approuvé")  # written over the damaged file
    drawer.get_by_role("button", name="Lu et approuvé", exact=True).click()
    _click_page(page)
    expect(page.get_by_label("Texte à ajouter")).to_have_text("Lu et approuvé")
    _validate(page)
