"""Step 79, several kept signatures, from the page (Chromium): the window « Signature » shows them as
thumbnails, each with its name, the last used first and chosen; a click or the arrows choose the one to place
(recipe points 1 and 6). Each is renamed in place and forgotten alone, and a new one, ticked by the user, is
added (2). « Signer et dater » lays the chosen one with the date, another is laid without it, and « Valider »
of a block changes the size of its own signature only (3). A field « Signer ici » offers the same list, with
or without the date, in its frame (4). A signature made for someone else is kept only when the user ticks the
box himself (7). « Options » forgets them all, and says how many. Thirty signatures never make the window
overflow.

The signatures are PNG built here, kept through the route of the page; the store is the folder of the
preferences of the test (fixture _preferences_file), never the real one.
"""

from __future__ import annotations

import base64
import datetime
import json

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs
from fixtures import e08_formulaires_pdfs as forms

BLOCK = ".e03-image"
KEEP = "Garder cette signature pour les prochaines fois"


def _png(shade: int) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 40), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(10, 10, 70, 30), (shade, 30, 90, 255))
    return pix.tobytes("png")


def _url(shade: int) -> str:
    return "data:image/png;base64," + base64.b64encode(_png(shade)).decode("ascii")


def _keep(page, *names):
    """One signature kept per name, the last one the last used; its shade is 10, 20, 30..."""
    for n, name in enumerate(names, 1):
        page.evaluate("(json) => Editor.api('/api/signature-gardee', {json})",
                      {"kind": "draw", "width": 100 + n, "height": 50, "png": _url(10 * n % 250), "name": name})


def _open(page, ui, name="contrat.pdf", data=None, pages=3):
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)


def _window(page, ui):
    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog.get_by_role("button", name="Utiliser cette signature")).to_be_focused()
    return dialog


def _names(dialog):
    return [r.get_attribute("aria-label") for r in dialog.get_by_role("radio").all()]


def _kept(page):
    return page.evaluate("Editor.api('/api/signature-gardee/liste')")["signatures"]


def _validate(page, message="Signature ajoutée."):
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text(message)


def _placed(page, shade, date=None):
    """The block to validate holds the signature `shade`, with the date or without it."""
    expect(page.get_by_alt_text("Signature à poser")).to_have_count(1)
    pixel = page.get_by_alt_text("Signature à poser").evaluate("""(img) => {
      const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight;
      const x = c.getContext('2d'); x.drawImage(img, 0, 0);
      return Array.from(x.getImageData(c.width / 2, c.height / 2, 1, 1).data); }""")
    assert pixel == [shade, 30, 90, 255]
    expect(page.locator(BLOCK).get_by_label("Date à poser")).to_have_count(1 if date else 0)
    if date:
        expect(page.locator(BLOCK).get_by_label("Date à poser")).to_have_text(date)


def _today():
    return datetime.date.today().strftime("%d/%m/%Y")


def test_thumbnails_named_the_last_used_first_one_chosen_by_click_or_arrows(page, ui):
    _keep(page, "Moi", "Initiales", "Pro")
    _open(page, ui)
    dialog = _window(page, ui)
    group = dialog.get_by_role("group", name="Signatures gardées")
    expect(group.get_by_role("radiogroup")).to_have_count(1)
    assert _names(dialog) == ["Pro", "Initiales", "Moi"]
    for radio, name, shade in zip(group.get_by_role("radio").all(), ["Pro", "Initiales", "Moi"], (30, 20, 10)):
        expect(radio.get_by_text(name, exact=True)).to_be_visible()
        assert radio.locator("img").get_attribute("src") == _url(shade)
    pro, initials, me = group.get_by_role("radio").all()
    expect(pro).to_be_checked()
    expect(pro.locator("svg")).to_be_visible()  # the mark of the chosen one, not its colour alone
    expect(initials.locator("svg")).to_be_hidden()
    initials.click()
    expect(initials).to_be_checked()
    expect(pro).not_to_be_checked()
    initials.press("ArrowRight")
    expect(me).to_be_checked()
    expect(me).to_be_focused()
    me.press("ArrowDown")
    expect(pro).to_be_focused()
    pro.press("ArrowLeft")
    expect(me).to_be_checked()
    assert [r.get_attribute("tabindex") for r in group.get_by_role("radio").all()] == ["-1", "-1", "0"]
    dialog.get_by_role("button", name="Utiliser cette signature").click()
    expect(dialog).to_have_count(0)
    _placed(page, 10)
    _validate(page)
    # used: it comes first at the next opening, with its size, and the sizes of the others stay
    assert [(s["name"], round(s["width"])) for s in _kept(page)] == [("Moi", 101), ("Pro", 103), ("Initiales", 102)]
    assert _names(_window(page, ui)) == ["Moi", "Pro", "Initiales"]


def test_renamed_in_place_by_entree_left_as_it_was_by_echap(page, ui):
    _keep(page, "Moi", "Pro")
    _open(page, ui)
    dialog = _window(page, ui)
    rename = dialog.get_by_role("button", name="Renommer")
    field = dialog.get_by_label("Nom de la signature")
    dialog.get_by_role("radio", name="Moi").click()
    rename.click()
    expect(field).to_be_focused()
    expect(field).to_have_value("Moi")
    field.fill("Autre chose")
    field.press("Escape")
    expect(field).to_have_count(0)
    expect(dialog).to_be_visible()  # Échap left the field, not the window
    expect(rename).to_be_focused()
    assert _names(dialog) == ["Pro", "Moi"]
    rename.click()
    field.fill("   ")
    field.press("Enter")
    expect(page.locator(".message.warning").last).to_contain_text("Saisissez un nom")
    field.fill("Signature personnelle")
    field.press("Enter")
    expect(dialog.get_by_role("radio", name="Signature personnelle")).to_be_checked()
    expect(field).to_have_count(0)
    rename.click()   # the button itself validates the name being typed
    field.fill("Perso")
    rename.click()
    expect(dialog.get_by_role("radio", name="Perso")).to_be_checked()
    expect(field).to_have_count(0)
    rename.click()   # and so does a click elsewhere
    field.fill("Personnelle")
    dialog.get_by_role("radio", name="Pro").click()
    expect(dialog.get_by_role("radio", name="Personnelle")).to_be_visible()
    expect(dialog.get_by_role("radio", name="Pro")).to_be_checked()
    assert [s["name"] for s in _kept(page)] == ["Pro", "Personnelle"]
    dialog.press("Escape")
    expect(dialog).to_have_count(0)


def test_a_refused_name_says_so_and_stays_to_be_corrected(page, ui):
    page.route("**/api/signature-gardee/*/nom", lambda route: route.fulfill(
        status=422, content_type="application/json",
        body=json.dumps({"error": "signature_gardee_write_failed", "detail": "x"})))
    _keep(page, "Moi")
    _open(page, ui)
    dialog = _window(page, ui)
    dialog.get_by_role("button", name="Renommer").click()
    dialog.get_by_label("Nom de la signature").fill("Autre")
    dialog.get_by_label("Nom de la signature").press("Enter")
    expect(page.locator(".message.error").last).to_contain_text("Le nom n'a pas pu être enregistré")
    expect(dialog.get_by_label("Nom de la signature")).to_have_value("Autre")


def test_each_is_forgotten_alone_and_a_double_click_forgets_one(page, ui, _preferences_file):
    agreed = {"Moi", "Pro"}  # B04: each is asked about by its name; the next one, under a double click, is refused
    page.on("dialog", lambda d: d.accept() if any(f"« {n} »" in d.message for n in agreed) else d.dismiss())
    _keep(page, "Moi", "Initiales", "Pro")
    _open(page, ui)
    dialog = _window(page, ui)
    forget = dialog.get_by_role("button", name="Oublier cette signature")
    dialog.get_by_role("radio", name="Moi").click()
    forget.click()
    expect(page.locator(".message.success").last).to_contain_text("Signature oubliée")
    expect(dialog.get_by_role("radio")).to_have_count(2)
    expect(dialog.get_by_role("radio", name="Pro")).to_be_checked()
    expect(dialog.get_by_label(KEEP)).to_be_checked()
    forget.dblclick()
    expect(dialog.get_by_role("group", name="Signature gardée")).to_be_visible()  # one left
    page.wait_for_timeout(300)
    assert [s["name"] for s in _kept(page)] == ["Initiales"] and _names(dialog) == ["Initiales"]
    agreed.add("Initiales")
    forget.click()
    expect(dialog.get_by_role("radio")).to_have_count(0)
    expect(dialog.get_by_label(KEEP)).not_to_be_checked()
    assert [p.name for p in _preferences_file.parent.glob("signature*") if p.suffix != ".lock"] == []


def _stroke(page, dialog):
    box = dialog.get_by_label("Cadre de dessin").bounding_box()
    page.mouse.move(box["x"] + 60, box["y"] + 60)
    page.mouse.down()
    page.mouse.move(box["x"] + 300, box["y"] + 120, steps=5)
    page.mouse.up()


def test_a_new_one_is_added_only_when_the_user_ticks_the_box(page, ui):
    _keep(page, "Moi", "Pro")
    _open(page, ui)
    # for someone else: the tick of the window goes at the first stroke, nothing is kept
    dialog = ui.signature_tab(page, "Dessiner")
    expect(dialog.get_by_label(KEEP)).to_be_checked()
    _stroke(page, dialog)
    expect(dialog.get_by_label(KEEP)).not_to_be_checked()
    dialog.get_by_role("button", name="Valider").click()
    _validate(page)
    assert [s["name"] for s in _kept(page)] == ["Pro", "Moi"]
    # ticked by the user: added, the others stay; a write of the page refused then tried again adds it once
    refusals = []

    def refuse_once(route):
        if refusals:
            route.continue_()
        else:
            refusals.append(1)
            route.fulfill(status=422, content_type="application/json", body='{"error": "busy", "detail": "x"}')

    page.route("**/api/overlay/signature-drawing", refuse_once)
    dialog = ui.signature_tab(page, "Dessiner")
    _stroke(page, dialog)
    dialog.get_by_label(KEEP).check()
    dialog.get_by_role("button", name="Valider").click()
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    page.wait_for_function("document.querySelector('.message.error')")
    expect(page.locator(BLOCK)).to_have_count(1)
    _validate(page)
    assert [s["name"] for s in _kept(page)] == ["Signature 1", "Pro", "Moi"]


def test_a_signature_begun_before_the_kept_ones_are_read_is_not_kept_by_itself(page, ui):
    _keep(page, "Moi")
    _open(page, ui)
    waiting = []
    page.route("**/api/signature-gardee/liste", lambda route: waiting.append(route))
    dialog = ui.signature_tab(page, "Saisir son nom")
    dialog.get_by_label("Nom", exact=True).fill("Paul")
    page.wait_for_function("document.querySelector('.sig-dlg')")
    waiting[0].continue_()
    expect(dialog.get_by_role("group", name="Signature gardée")).to_be_visible()
    expect(dialog.get_by_label(KEEP)).not_to_be_checked()
    expect(dialog.get_by_label("Nom", exact=True)).to_be_focused()


def test_at_thirty_the_message_says_to_forget_one_and_the_window_holds(page, ui):
    _keep(page, *[f"N{n}" for n in range(1, 31)])
    _open(page, ui)
    for size in ({"width": 1280, "height": 900}, {"width": 900, "height": 560}):
        page.set_viewport_size(size)
        dialog = _window(page, ui)
        expect(dialog.get_by_role("radio")).to_have_count(30)
        band = dialog.get_by_role("radiogroup")
        assert band.evaluate("(b) => b.scrollHeight > b.clientHeight && b.scrollWidth <= b.clientWidth")
        box = dialog.bounding_box()
        assert box["y"] >= 0 and box["y"] + box["height"] <= size["height"]
        assert dialog.evaluate("(d) => d.scrollWidth <= d.clientWidth")
        dialog.get_by_role("radio", name="N30").press("End")
        expect(dialog.get_by_role("radio", name="N1", exact=True)).to_be_in_viewport()
        cancel = dialog.get_by_role("button", name="Annuler")
        cancel.scroll_into_view_if_needed()
        expect(cancel).to_be_in_viewport()
        cancel.click()
    page.set_viewport_size({"width": 1280, "height": 900})
    dialog = _window(page, ui)
    _stroke(page, dialog)
    dialog.get_by_label(KEEP).check()
    dialog.locator(".dlg-f").get_by_role("button", name="Valider").click()
    _validate(page)
    expect(page.locator(".message.warning").last).to_contain_text("oubliez-en une")
    assert len(_kept(page)) == 30


def test_one_signed_and_dated_then_another_without_the_date(page, ui):
    _keep(page, "Moi", "Pro")
    _open(page, ui)
    dated = page.locator("#sg-sign-and-date")
    dialog = _window(page, ui)
    dialog.get_by_role("radio", name="Moi").click()
    dialog.get_by_role("button", name="Annuler").click()
    expect(dated).to_have_attribute("title", "Votre signature « Moi », et la date du jour dessous, à placer puis valider")
    dated.click()   # the one chosen in the window, not the last used
    _placed(page, 10, _today())
    _validate(page, "Signature et date ajoutées.")
    dialog = _window(page, ui)
    dialog.get_by_role("radio", name="Pro").click()
    dialog.get_by_role("button", name="Utiliser cette signature").click()
    _placed(page, 20)
    _validate(page)
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature dessinée"
    # « Utiliser avec la date » of the window
    dialog = _window(page, ui)
    dialog.get_by_role("radio", name="Moi").click()
    dialog.get_by_role("button", name="Utiliser avec la date").click()
    _placed(page, 10, _today())
    _validate(page, "Signature et date ajoutées.")
    assert [(s["name"], round(s["width"])) for s in _kept(page)] == [("Moi", 101), ("Pro", 102)]


def test_sign_and_date_takes_the_last_used_without_a_choice_or_once_the_chosen_is_gone(page, ui):
    _keep(page, "Moi", "Pro")
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    _open(page, ui)
    ui.open_task(page, "Ajouter")
    dated = page.locator("#sg-sign-and-date")
    expect(dated).to_have_attribute("title", "Votre signature « Pro », et la date du jour dessous, à placer puis valider")
    dated.click()
    _placed(page, 20, _today())
    page.locator(BLOCK).get_by_role("button", name="Annuler").click()
    dialog = _window(page, ui)
    dialog.get_by_role("radio", name="Moi").click()
    dialog.get_by_role("button", name="Annuler").click()
    # forgotten by another tab
    page.evaluate("Editor.api('/api/signature-gardee/premiere', {method: 'DELETE'})")
    dated.click()
    _placed(page, 20, _today())
    expect(dated).to_have_attribute("title", "Votre signature gardée, et la date du jour dessous, à placer puis valider")


@pytest.mark.parametrize("button, date", [("Utiliser cette signature", False), ("Utiliser avec la date", True)])
def test_a_field_signer_ici_offers_the_same_list_and_holds_the_chosen_one(page, ui, button, date):
    _keep(page, "Moi", "Pro")
    _open(page, ui, "champ.pdf", forms.signature_pdf(), 1)
    page.locator("#form-layer").get_by_role("button", name="Signer : signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog.get_by_role("button", name="Utiliser cette signature")).to_be_focused()
    assert _names(dialog) == ["Pro", "Moi"]
    dialog.get_by_role("radio", name="Moi").click()
    dialog.get_by_role("button", name=button).click()
    _placed(page, 10, _today() if date else None)
    # in the frame of the field (50, 120, 250, 180)
    img = page.locator("#page-image").bounding_box()
    s = img["width"] / 595
    holder = page.locator(BLOCK + (" .e48-dated" if date else " img")).bounding_box()
    shown = pymupdf.Rect((holder["x"] - img["x"]) / s, (holder["y"] - img["y"]) / s,
                         (holder["x"] + holder["width"] - img["x"]) / s, (holder["y"] + holder["height"] - img["y"]) / s)
    assert pymupdf.Rect(49, 119, 251, 181).contains(shown), shown
    _validate(page, "Signature et date ajoutées." if date else "Signature ajoutée.")


def test_options_forgets_them_all_and_says_how_many(page, _preferences_file):
    _keep(page, "Moi", "Initiales", "Pro")
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    page.get_by_role("button", name="Options", exact=True).click()
    state = page.locator("#e58-forget-signature-state")
    expect(state).to_have_text("3 signatures sont gardées sur ce PC.")
    expect(page.locator("#e58-forget-signature-line-now")).to_have_text("3 gardées")
    page.locator("#e58-forget-signature").click()
    expect(state).to_have_text("Aucune signature n'est gardée.")
    assert asked == ["Oublier les 3 signatures gardées ? Leurs fichiers sont supprimés de ce PC."]
    assert [p.name for p in _preferences_file.parent.glob("signature*") if p.suffix != ".lock"] == []
