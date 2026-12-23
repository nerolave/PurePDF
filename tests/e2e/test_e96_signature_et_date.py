"""Step 96, from the page (Chromium): a signature and a date written by hand, kept apart and laid apart.

The window « Signature » has two frames and three buttons (points 1 and 2); on the page the two are
independent blocks, each moved, resized, given up and validated alone, written with a transparent
background (3); a kept date of another day says so and is rewritten in one click (4); « Signer et
dater » lays the kept signature and the kept date (5); a field « Signer ici » works still, and « Oublier »
removes the files (6).

The strokes are drawn here, or a PNG kept through the routes; the store is the folder of the preferences
of the test (fixture _preferences_file), never the real one.
"""

from __future__ import annotations

import base64
import datetime
import json
import re

import pymupdf
import pytest
from playwright.sync_api import expect

from options_fenetre import ouvrir
from test_e71_glisser_au_doigt import centre, finger_page, slide  # noqa: F401 (finger_page: a fixture)

from fixtures import e03_pdfs
from fixtures import e08_formulaires_pdfs as forms

BLOCK = ".e03-image"
KEEP = "Garder cette signature pour les prochaines fois"
KEEP_DATE = "Garder cette date pour les prochaines fois"
SIGN, DATE = "Signature à poser", "Date à poser"


def _url(shade: int, width=80, height=40) -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(10, 10, width - 10, height - 10), (shade, 30, 90, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def _keep_signature(page, shade=20, name="Pro"):
    page.evaluate("(json) => Editor.api('/api/signature-gardee', {json})",
                  {"kind": "draw", "width": 100, "height": 50, "png": _url(shade), "name": name})


def _keep_date(page, days_ago=0):
    day = (datetime.date.today() - datetime.timedelta(days=days_ago)).isoformat()
    page.evaluate("(json) => Editor.api('/api/signature-gardee/date', {json})",
                  {"day": day, "width": 90, "height": 18, "png": _url(200, 100, 20 + 10)})
    return day


def _open(page, ui, data=None, name="contrat.pdf", pages=3):
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)


def _window(page, ui):
    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_have_attribute("data-ready", "true")
    return dialog


def _write(page, dialog, frame):
    box = dialog.get_by_label(frame).bounding_box()
    page.mouse.move(box["x"] + 50, box["y"] + 50)
    page.mouse.down()
    page.mouse.move(box["x"] + 150, box["y"] + 90, steps=4)
    page.mouse.move(box["x"] + 250, box["y"] + 50, steps=4)
    page.mouse.up()


def _pose(dialog, which):
    dialog.get_by_role("button", name=which, exact=True).click()


def _block(page, alt):
    return page.locator(BLOCK).filter(has=page.get_by_alt_text(alt))


def _validate(page, alt):
    _block(page, alt).get_by_role("button", name="Valider").click()
    expect(_block(page, alt)).to_have_count(0)


def _images(page, tmp_path, number=0):
    """The images of page `number` as saved: (rectangle, whether its background is transparent)."""
    target = tmp_path / f"lu-{len(list(tmp_path.iterdir()))}.pdf"
    page.evaluate("(path) => Editor.api('/api/document/save', {json: {path, overwrite: true}})", str(target))
    with pymupdf.open(target) as doc:
        return [(pymupdf.Rect(rect), info[1] > 0) for info in doc[number].get_images(full=True)
                for rect in doc[number].get_image_rects(info[0])]


def _place(page, alt):
    """The place of a block, in points of the page."""
    box = page.get_by_alt_text(alt).bounding_box()
    img = page.locator("#page-image").bounding_box()
    s = img["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    x, y = (box["x"] - img["x"]) / s, (box["y"] - img["y"]) / s
    return pymupdf.Rect(x, y, x + box["width"] / s, y + box["height"] / s)


def _drag(page, locator, dx, dy):
    box = locator.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=5)
    page.mouse.up()


def _both(page, ui):
    _keep_signature(page)
    _keep_date(page)
    _open(page, ui)
    _pose(_window(page, ui), "Poser les deux")
    expect(page.locator(BLOCK)).to_have_count(2)


def _near(a, b, gap=1.5):
    return all(abs(u - v) < gap for u, v in zip(a, b))


# ---- the window (1, 2) ----

def test_both_written_kept_apart_only_when_ticked(page, ui, _preferences_file):
    folder = _preferences_file.parent
    _open(page, ui)
    dialog = _window(page, ui)
    for frame in ("Ma signature", "Ma date manuscrite"):
        expect(dialog.get_by_role("region", name=frame)).to_be_visible()
    expect(dialog.get_by_label(KEEP)).not_to_be_checked()
    expect(dialog.get_by_label(KEEP_DATE)).not_to_be_checked()
    _write(page, dialog, "Cadre de dessin")
    _write(page, dialog, "Cadre de la date")
    dialog.get_by_label(KEEP_DATE).check()
    _pose(dialog, "Poser les deux")
    expect(dialog).to_have_count(0)
    expect(page.locator(BLOCK)).to_have_count(2)
    _validate(page, SIGN)
    _validate(page, DATE)
    expect(page.locator(".message.success").first).to_be_visible()
    kept = {p.name for p in folder.iterdir()}
    assert {"date_manuscrite.json", "date_manuscrite.png"} <= kept
    assert not [n for n in kept if n.startswith("signature") and not n.endswith(".lock")]
    stored = json.loads((folder / "date_manuscrite.json").read_text(encoding="utf-8"))
    assert stored["day"] == datetime.date.today().isoformat()
    dialog = _window(page, ui)
    expect(dialog.get_by_alt_text("Date gardée")).to_be_visible()
    expect(dialog.get_by_text("Écrite et gardée aujourd'hui.")).to_be_visible()


def test_a_missing_writing_is_dimmed_and_its_button_says_what_to_do(page, ui):
    _open(page, ui)
    dialog = _window(page, ui)
    names = ("Poser la date seule", "Poser la signature seule", "Poser les deux")
    date, sign, both = (dialog.get_by_role("button", name=n, exact=True) for n in names)
    for b in (date, sign, both):
        expect(b).to_have_class("btn lg is-missing" if b is not sign else "btn lg primary is-missing")
    date.click()
    expect(page.locator(".message.error").last).to_contain_text("La date n'est pas écrite")
    alert = dialog.get_by_role("alert")
    expect(alert).to_contain_text("La date n'est pas écrite")  # in the window too, over its veil
    sign.click()
    expect(page.locator(".message.error").last).to_contain_text("Le cadre est vide")
    expect(alert).to_contain_text("Le cadre est vide")
    _write(page, dialog, "Cadre de dessin")
    expect(sign).to_have_class("btn lg primary")
    expect(alert).to_have_count(0)  # done: no longer said
    expect(both).to_have_attribute("title", "Écrivez d'abord votre date")
    both.click()
    expect(page.locator(".message.error").last).to_contain_text("La date n'est pas écrite")
    expect(dialog).to_be_visible()
    expect(page.locator(BLOCK)).to_have_count(0)
    _write(page, dialog, "Cadre de la date")
    expect(both).to_have_class("btn lg primary")
    dialog.get_by_role("button", name="Récrire la date").click()
    expect(both).to_have_class("btn lg is-missing")


@pytest.mark.parametrize("which, laid", [("Poser la date seule", DATE), ("Poser la signature seule", SIGN)])
def test_one_alone(page, ui, tmp_path, which, laid):
    _keep_signature(page)
    _keep_date(page)
    _open(page, ui)
    _pose(_window(page, ui), which)
    expect(page.locator(BLOCK)).to_have_count(1)
    _validate(page, laid)
    assert page.evaluate("Editor.state.doc.undo_label") == (
        "Ajout d'une date manuscrite" if laid == DATE else "Ajout d'une signature dessinée")
    assert len(_images(page, tmp_path)) == 1


def test_an_image_chosen_comes_back_in_the_window_with_the_date_written(page, ui):
    _open(page, ui)
    dialog = ui.signature_tab(page, "Image")
    _write(page, dialog, "Cadre de la date")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Choisir une image").click()
    chooser.value.set_files({"name": "s.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()})
    expect(dialog.get_by_alt_text("Image choisie")).to_be_visible()
    _pose(dialog, "Poser les deux")
    expect(page.locator(BLOCK)).to_have_count(2)


def test_an_image_not_chosen_yet_is_asked_for_by_the_button(page, ui):
    _open(page, ui)
    dialog = ui.signature_tab(page, "Image")
    _write(page, dialog, "Cadre de la date")
    with page.expect_file_chooser() as chooser:
        _pose(dialog, "Poser les deux")
    chooser.value.set_files({"name": "s.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()})
    expect(page.locator(BLOCK)).to_have_count(2)


def test_nouvelle_gives_the_tabs_and_a_thumbnail_comes_back_to_the_kept_one(page, ui):
    _keep_signature(page)
    _open(page, ui)
    dialog = _window(page, ui)
    expect(dialog.get_by_alt_text("Signature choisie")).to_be_visible()
    expect(dialog.get_by_role("tablist")).to_be_hidden()
    # in the panel, no way of signing is marked while the kept one is shown
    expect(page.locator("#tool-signature")).to_have_class(re.compile(r"\bis-on\b"))
    expect(page.locator(".trio button.is-on")).to_have_count(0)
    expect(dialog.get_by_label(KEEP)).to_be_hidden()
    dialog.get_by_role("button", name="Nouvelle").click()
    expect(dialog.get_by_role("tablist")).to_be_visible()
    _write(page, dialog, "Cadre de dessin")
    expect(dialog.get_by_role("radio", name="Pro")).not_to_be_checked()
    dialog.get_by_role("radio", name="Pro").click()
    _pose(dialog, "Poser la signature seule")
    expect(page.get_by_alt_text(SIGN)).to_have_attribute("src", _url(20))


# ---- two independent blocks (3) ----

def test_each_moved_and_resized_alone_then_both_written_transparent(page, ui, tmp_path):
    _both(page, ui)
    sign, date = _place(page, SIGN), _place(page, DATE)
    assert not sign.intersects(date)
    bars = [_block(page, alt).locator(".e03-bar").bounding_box() for alt in (DATE, SIGN)]
    assert bars[0]["x"] + bars[0]["width"] <= bars[1]["x"]  # neither covers the buttons of the other
    assert all(bar["height"] < 50 for bar in bars)  # « Valider » and « Annuler » on one row
    _drag(page, page.get_by_alt_text(DATE), -40, 120)
    assert _near(_place(page, SIGN), sign)
    moved = _place(page, DATE)
    assert moved.y0 > date.y0 + 50 and abs(moved.width - date.width) < 1
    _drag(page, _block(page, SIGN).locator(".e03-resize"), 40, 0)
    assert _place(page, SIGN).width > sign.width + 15
    assert _near(_place(page, DATE), moved)
    sign, date = _place(page, SIGN), _place(page, DATE)
    _validate(page, DATE)
    expect(_block(page, SIGN)).to_have_count(1)  # the other one stays, where it was
    assert _near(_place(page, SIGN), sign)
    _validate(page, SIGN)
    got = _images(page, tmp_path)
    assert len(got) == 2 and all(transparent for _, transparent in got)
    assert any(_near(rect, date) for rect, _ in got) and any(_near(rect, sign) for rect, _ in got), (got, date, sign)


@pytest.mark.parametrize("gone, stays", [(DATE, SIGN), (SIGN, DATE)])
def test_one_given_up_leaves_the_other(page, ui, tmp_path, gone, stays):
    _both(page, ui)
    _block(page, gone).get_by_role("button", name="Annuler").click()
    expect(_block(page, gone)).to_have_count(0)
    _validate(page, stays)
    assert len(_images(page, tmp_path)) == 1


def test_echap_gives_up_the_one_in_front_and_ctrl_z_both(page, ui):
    _both(page, ui)
    page.keyboard.press("Escape")
    expect(_block(page, SIGN)).to_have_count(0)
    expect(_block(page, DATE)).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator("#tool-pill")).to_be_hidden()
    _pose(_window(page, ui), "Poser les deux")
    expect(page.locator(BLOCK)).to_have_count(2)
    page.keyboard.press("Control+z")
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.info").last).to_contain_text("Pose de la signature et de la date abandonnée")
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_ctrl_entree_validates_one_after_the_other_and_each_is_undone_alone(page, ui, tmp_path):
    _both(page, ui)
    page.keyboard.press("Control+Enter")
    expect(_block(page, SIGN)).to_have_count(0)
    page.keyboard.press("Control+Enter")
    expect(page.locator(BLOCK)).to_have_count(0)
    assert len(_images(page, tmp_path)) == 2
    page.keyboard.press("Control+z")
    expect(page.locator(".message.info, .message.success").last).to_contain_text("annulée")
    assert len(_images(page, tmp_path)) == 1


def test_both_valider_at_once_write_both(page, ui, tmp_path):
    _both(page, ui)
    page.evaluate("""() => [...document.querySelectorAll('.e03-image button')]
      .filter((b) => b.textContent === 'Valider').forEach((b) => b.click())""")
    expect(page.locator(BLOCK)).to_have_count(0)
    assert len(_images(page, tmp_path)) == 2


def test_a_refused_date_stays_with_its_buttons(page, ui, tmp_path):
    _both(page, ui)
    page.route("**/date/poser", lambda route: route.fulfill(
        status=422, content_type="application/json", body='{"error": "busy", "detail": "x"}'))
    _block(page, DATE).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.error").last).to_be_visible()
    _validate(page, SIGN)
    page.unroute("**/date/poser")
    _validate(page, DATE)
    assert len(_images(page, tmp_path)) == 2


def test_a_new_one_laid_applies_both_waiting(page, ui, tmp_path):
    _both(page, ui)
    _pose(_window(page, ui), "Poser la date seule")
    page.wait_for_function("document.querySelectorAll('.e03-image').length === 1"
                           " && Editor.state.doc.undo_label === \"Ajout d'une date manuscrite\"")
    expect(page.get_by_alt_text(DATE)).to_have_count(1)
    assert len(_images(page, tmp_path)) == 2


def test_another_page_and_a_save_keep_both_waiting_on_their_page(page, ui, tmp_path):
    _both(page, ui)
    page.locator('.thumb[data-page="1"]').click()
    page.wait_for_function("Editor.state.page === 1")
    assert _images(page, tmp_path) == []  # saved without them: nothing is written before « Valider »
    page.evaluate("Editor.refresh()")
    page.locator('.thumb[data-page="0"]').click()
    page.wait_for_function("Editor.state.page === 0")
    expect(page.locator(BLOCK)).to_have_count(2)
    _validate(page, DATE)
    _validate(page, SIGN)
    assert len(_images(page, tmp_path)) == 2 and _images(page, tmp_path, 1) == []


def test_another_document_takes_both_away(page, ui):
    _both(page, ui)
    ui.open_bytes(page, "autre.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "autre.pdf", 3)
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator("#tool-pill")).to_be_hidden()


# ---- the day of the date (4), « Signer et dater » (5) ----

def test_a_date_of_another_day_says_so_can_be_laid_and_is_rewritten_in_one_click(page, ui, _preferences_file):
    _keep_signature(page)
    day = _keep_date(page, 4)
    _open(page, ui)
    dialog = _window(page, ui)
    said = "Gardée le " + "/".join(reversed(day.split("-"))) + "\u00a0: elle n'est plus du jour."
    expect(dialog.get_by_text(said, exact=True)).to_be_visible()
    _pose(dialog, "Poser la date seule")
    _validate(page, DATE)
    stored = _preferences_file.parent / "date_manuscrite.json"
    assert json.loads(stored.read_text(encoding="utf-8"))["day"] == day  # used again, it does not grow young
    dialog = _window(page, ui)
    dialog.get_by_role("button", name="Récrire la date").click()
    expect(dialog.get_by_alt_text("Date gardée")).to_be_hidden()
    expect(dialog.get_by_label(KEEP_DATE)).to_be_checked()  # in the place of the old one
    _write(page, dialog, "Cadre de la date")
    _pose(dialog, "Poser les deux")
    _validate(page, DATE)
    assert json.loads(stored.read_text(encoding="utf-8"))["day"] == datetime.date.today().isoformat()


def test_sign_and_date_lays_both_kept_ones(page, ui):
    _keep_signature(page)
    _keep_date(page)
    _open(page, ui)
    ui.open_task(page, "Ajouter")
    page.locator("#sg-sign-and-date").click()
    expect(page.get_by_alt_text(SIGN)).to_have_count(1)
    expect(page.get_by_alt_text(DATE)).to_have_count(1)
    assert abs(_place(page, SIGN).width - 100) < 1 and abs(_place(page, DATE).width - 90) < 1


@pytest.mark.parametrize("signed, days, said", [
    (False, 0, "Aucune signature n'est gardée"), (True, None, "Aucune date manuscrite n'est gardée"),
    (True, 1, "n'est plus du jour")])
def test_sign_and_date_opens_the_window_when_something_is_missing(page, ui, signed, days, said):
    if signed:
        _keep_signature(page)
    if days is not None:
        _keep_date(page, days)
    _open(page, ui)
    ui.open_task(page, "Ajouter")
    page.locator("#sg-sign-and-date").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_have_attribute("data-ready", "true")
    expect(dialog.get_by_role("alert")).to_contain_text(said)
    expect(page.locator(".message.warning").last).to_contain_text(said)
    expect(page.locator(BLOCK)).to_have_count(0)


def test_both_written_and_moved_with_a_finger(finger_page, ui, tmp_path):
    page = finger_page
    _open(page, ui)
    dialog = _window(page, ui)
    for frame in ("Cadre de dessin", "Cadre de la date"):
        box = dialog.get_by_label(frame).bounding_box()
        slide(page, (box["x"] + 50, box["y"] + 50), (box["x"] + 250, box["y"] + 90))
    _pose(dialog, "Poser les deux")
    expect(page.locator(BLOCK)).to_have_count(2)
    sign, date = _place(page, SIGN), _place(page, DATE)
    x, y = centre(page.get_by_alt_text(DATE).bounding_box())
    slide(page, (x, y), (x, y + 120))
    assert _place(page, DATE).y0 > date.y0 + 50 and _near(_place(page, SIGN), sign)
    for alt in (DATE, SIGN):
        button = _block(page, alt).get_by_role("button", name="Valider")
        page.touchscreen.tap(*centre(button.bounding_box()))
        expect(_block(page, alt)).to_have_count(0)
    assert len(_images(page, tmp_path)) == 2


# ---- « Signer ici », « Oublier » (6) ----

def test_a_field_takes_the_signature_and_the_date_goes_next_to_it(page, ui):
    _keep_signature(page)
    _keep_date(page)
    _open(page, ui, forms.signature_pdf(), "champ.pdf", 1)
    page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_have_attribute("data-ready", "true")
    _pose(dialog, "Poser les deux")
    expect(page.locator(BLOCK)).to_have_count(2)
    sign, date = _place(page, SIGN), _place(page, DATE)
    assert pymupdf.Rect(49, 119, 251, 181).contains(sign) and not sign.intersects(date)
    _validate(page, SIGN)
    _validate(page, DATE)


def test_the_date_is_forgotten_in_the_window_and_in_the_options(page, ui, _preferences_file):
    folder = _preferences_file.parent
    _keep_signature(page)
    _keep_date(page)
    _open(page, ui)
    dialog = _window(page, ui)
    dialog.get_by_role("button", name="Oublier la date").click()
    expect(page.locator(".message.success").last).to_contain_text("Date oubliée")
    expect(dialog.get_by_label(KEEP_DATE)).not_to_be_checked()
    assert not list(folder.glob("date_manuscrite*"))
    assert (folder / "signature_gardee.json").exists()
    dialog.get_by_role("button", name="Annuler").click()
    _keep_date(page)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    ouvrir(page, "Gardé sur ce PC")
    state = page.locator("#e58-forget-signature-state")
    expect(state).to_have_text("Une signature et une date manuscrite sont gardées sur ce PC.")
    page.locator("#e58-forget-signature").click()
    expect(state).to_have_text("Aucune signature n'est gardée.")
    assert asked == ["Oublier la signature et la date manuscrite gardées\u00a0? Leurs fichiers sont supprimés de ce PC."]
    assert not [p for p in folder.iterdir() if p.name.startswith(("date_manuscrite", "signature")) and p.suffix != ".lock"]


@pytest.mark.parametrize("width, height", [(1280, 900), (900, 560), (520, 700)])
def test_the_window_holds_in_a_narrow_one(page, ui, width, height):
    _keep_signature(page)
    _keep_date(page, 2)
    _open(page, ui)
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("EditorSignature.window(null)")
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_have_attribute("data-ready", "true")
    box = dialog.bounding_box()
    assert box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= width and box["y"] + box["height"] <= height
    assert dialog.evaluate("(d) => d.scrollWidth <= d.clientWidth")
    for name in ("Poser la date seule", "Poser la signature seule", "Poser les deux"):
        expect(dialog.get_by_role("button", name=name, exact=True)).to_be_in_viewport(ratio=1)
