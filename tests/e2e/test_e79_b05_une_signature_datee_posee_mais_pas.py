"""Step 79, defect found by the ergonomics pass, corrected by decision of the human (2026-12-17): a signature
laid but not validated yet disappeared without a word when another one was laid (recipe point 3: a dated
signature, then another without the date, the first « Valider » forgotten).

Since step 96 the date is written by hand and lies in its own block, next to the one of the signature: a dated
signature waits as two blocks, written and undone one by one.

Expected: laying a signature applies first the one still waiting, whatever the way of making either; Ctrl+Z
takes each back on its own. When the first cannot be applied it stays on screen, a message says so and the
second is not laid (nor lost, when it has just been made in the window). One gesture held or doubled lays one
signature. The other blocks (an image) keep their behaviour: the next one takes their place, unwritten.
"""

from __future__ import annotations

import base64
import json

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs
from fixtures import e08_formulaires_pdfs as forms

BLOCK = ".e03-image"
WRITES = ["**/api/overlay/signature-drawing", "**/api/signature-gardee/date/poser", "**/api/overlay/image"]


def _png(shade: int) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 40), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(10, 10, 70, 30), (shade, 30, 90, 255))
    return pix.tobytes("png")


def _url(shade: int) -> str:
    return "data:image/png;base64," + base64.b64encode(_png(shade)).decode("ascii")


def _start(page, ui, data=None, name="contrat.pdf", pages=3):
    """« Moi » (shade 10), « Pro » (20, the last used) and a date of the day (200) kept, a document open."""
    ui.keep_date(page)
    for shade, kept in ((10, "Moi"), (20, "Pro")):
        page.evaluate("(json) => Editor.api('/api/signature-gardee', {json})",
                      {"kind": "draw", "width": 100, "height": 50, "png": _url(shade), "name": kept})
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)


def _window(page, ui):
    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_have_attribute("data-ready", "true")
    return dialog


def _lay(page, ui, name, dated):
    dialog = _window(page, ui)
    dialog.get_by_role("radio", name=name).click()
    dialog.get_by_role("button", name="Poser les deux" if dated else "Poser la signature seule").click()
    expect(dialog).to_have_count(0)


def _waiting(page, shade, dated):
    """The signature `shade` alone waits on screen, with the date in its own block or without it."""
    expect(page.get_by_alt_text("Signature à poser")).to_have_attribute("src", _url(shade))
    expect(page.locator(BLOCK)).to_have_count(2 if dated else 1)
    expect(page.get_by_alt_text("Date à poser")).to_have_count(1 if dated else 0)


def _held(page, tmp_path, number=0):
    """What page `number` of the document holds: the shades of its signatures in their order, how many dates."""
    target = tmp_path / f"lu-{len(list(tmp_path.iterdir()))}.pdf"
    page.evaluate("(path) => Editor.api('/api/document/save', {json: {path, overwrite: true}})", str(target))
    with pymupdf.open(target) as doc:
        shades = []
        for info in doc[number].get_images(full=True):
            pix = pymupdf.Pixmap(doc, info[0])
            shades.append(pix.pixel(pix.width // 2, pix.height // 2)[0])
        return [s for s in shades if s != 200], shades.count(200)


def _validate(page):
    for left in range(page.locator(BLOCK).count() - 1, -1, -1):
        page.locator(BLOCK).first.get_by_role("button", name="Valider").click()
        expect(page.locator(BLOCK)).to_have_count(left)


def _undo(page, times):
    for _ in range(times):
        before = page.evaluate("Editor.state.doc.revision")
        page.keyboard.press("Control+z")
        page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=before)


def _refuse(page):
    """Every write of a signature refused until the returned function is called. Laid before the opening."""
    on = [True]

    def answer(route):
        if on[0]:
            route.fulfill(status=422, content_type="application/json",
                          body=json.dumps({"error": "unknown_image", "detail": "x"}))
        else:
            route.continue_()
    for pattern in WRITES:
        page.route(pattern, answer)
    return lambda: on.__setitem__(0, False)


@pytest.mark.parametrize("first_dated", [True, False], ids=["dated_then_not", "not_dated_then_dated"])
def test_the_second_signature_applies_the_first_and_each_is_undone_alone(page, ui, tmp_path, first_dated):
    _start(page, ui)
    _lay(page, ui, "Moi", first_dated)
    _waiting(page, 10, first_dated)
    _lay(page, ui, "Pro", not first_dated)
    _waiting(page, 20, not first_dated)
    expect(page.locator(".message.success").last).to_have_text(
        "Date ajoutée." if first_dated else "Signature ajoutée.")
    assert _held(page, tmp_path) == ([10], 1 if first_dated else 0)
    _validate(page)
    shades, dates = _held(page, tmp_path)
    assert (sorted(shades), dates) == ([10, 20], 1)
    page.evaluate("document.activeElement && document.activeElement.blur()")
    _undo(page, 1 if first_dated else 2)  # a date and its signature are two operations
    expect(page.locator(".message").last).to_contain_text("Opération annulée")
    assert _held(page, tmp_path) == ([10], 1 if first_dated else 0)
    _undo(page, 2 if first_dated else 1)
    assert page.evaluate("Editor.state.doc.can_undo") is False
    assert _held(page, tmp_path) == ([], 0)


def test_undo_with_the_second_waiting_takes_it_back_then_the_first(page, ui, tmp_path):
    _start(page, ui)
    _lay(page, ui, "Moi", True)
    _lay(page, ui, "Pro", False)
    _waiting(page, 20, False)
    page.locator("#btn-undo").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    assert _held(page, tmp_path) == ([10], 1)
    _undo(page, 2)
    assert page.evaluate("Editor.state.doc.can_undo") is False
    assert _held(page, tmp_path) == ([], 0)


def test_sign_and_date_applies_the_one_waiting_and_a_double_click_lays_one(page, ui, tmp_path):
    _start(page, ui)
    _lay(page, ui, "Moi", False)
    ui.open_task(page, "Ajouter")
    page.locator("#sg-sign-and-date").dblclick()
    _waiting(page, 10, True)  # « Moi » was chosen in the window
    page.wait_for_timeout(400)
    assert _held(page, tmp_path) == ([10], 0)  # the double click applied the first only


def test_entree_held_on_the_button_lays_one(page, ui, tmp_path):
    _start(page, ui)
    ui.open_task(page, "Ajouter")
    page.locator("#sg-sign-and-date").focus()
    for _ in range(12):  # the same key down again: the repetition of a key held
        page.keyboard.down("Enter")
        page.wait_for_timeout(40)
    page.keyboard.up("Enter")
    _waiting(page, 20, True)
    page.wait_for_timeout(300)
    assert _held(page, tmp_path) == ([], 0)


def test_a_new_signature_drawn_or_chosen_as_a_file_applies_the_one_waiting(page, ui, tmp_path):
    _start(page, ui)
    _lay(page, ui, "Moi", True)
    _draw(page, _window(page, ui))
    expect(page.get_by_role("dialog", name="Signature")).to_have_count(0)
    expect(page.locator(BLOCK)).to_have_count(1)
    assert _held(page, tmp_path) == ([10], 1)
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files({"name": "s.png", "mimeType": "image/png", "buffer": _png(90)})
    page.wait_for_function("document.querySelector('.e03-image') && Editor.state.doc.undo_label"
                           " && document.querySelector('.e03-image img').naturalWidth === 80")
    shades, dates = _held(page, tmp_path)
    assert len(shades) == 2 and shades[0] == 10 and dates == 1
    _validate(page)
    assert len(_held(page, tmp_path)[0]) == 3


def _draw(page, dialog):
    if dialog.get_by_role("button", name="Nouvelle").is_visible():
        dialog.get_by_role("button", name="Nouvelle").click()
    box = dialog.get_by_label("Cadre de dessin").bounding_box()
    page.mouse.move(box["x"] + 60, box["y"] + 60)
    page.mouse.down()
    page.mouse.move(box["x"] + 300, box["y"] + 120, steps=5)
    page.mouse.up()
    dialog.locator(".dlg-f").get_by_role("button", name="Poser la signature seule").click()


def test_a_first_signature_refused_stays_and_the_second_is_not_laid(page, ui, tmp_path):
    accept = _refuse(page)
    _start(page, ui)
    _lay(page, ui, "Moi", True)
    _lay(page, ui, "Pro", False)
    expect(page.locator(".message").last).to_contain_text("n'a pas pu être appliquée")
    expect(page.locator(".message").last).to_contain_text("n'est pas posée")
    _waiting(page, 10, True)
    assert page.evaluate("Editor.state.doc.can_undo") is False
    # one drawn meanwhile is not lost: its window stays open with it
    dialog = _window(page, ui)
    _draw(page, dialog)
    expect(page.locator(".message").last).to_contain_text("n'a pas pu être appliquée")
    expect(dialog).to_be_visible()
    expect(dialog).not_to_have_attribute("data-laying", "true")  # refused: else the accept below would serve it
    _waiting(page, 10, True)
    accept()
    dialog.locator(".dlg-f").get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)
    expect(page.get_by_alt_text("Date à poser")).to_have_count(0)
    assert _held(page, tmp_path) == ([10], 1)


def test_an_image_signature_refused_stays_too(page, ui):
    """A kept image: the refusal « image no longer available » closes its block at « Valider », never here."""
    _refuse(page)
    ui.keep_date(page)
    ui.open_bytes(page, "contrat.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "contrat.pdf", 3)
    page.evaluate("(json) => Editor.api('/api/signature-gardee', {json})",
                  {"kind": "draw", "width": 100, "height": 50, "png": _url(20), "name": "Pro"})
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files({"name": "s.png", "mimeType": "image/png", "buffer": _png(90)})
    expect(page.locator(BLOCK)).to_have_count(1)
    src = page.get_by_alt_text("Signature à poser").get_attribute("src")
    page.locator("#sg-sign-and-date").click()
    expect(page.locator(".message").last).to_contain_text("n'a pas pu être appliquée")
    expect(page.get_by_alt_text("Signature à poser")).to_have_attribute("src", src)


def test_valider_still_on_its_way_is_waited_for(page, ui, tmp_path):
    _start(page, ui)
    page.evaluate("""() => { const real = window.fetch;
      window.fetch = async (url, init) => {
        if (String(url).includes('/signature-drawing')) await new Promise((r) => setTimeout(r, 700));
        return real(url, init); }; }""")
    _lay(page, ui, "Moi", False)
    page.evaluate("""() => {
      [...document.querySelectorAll('.e03-image button')].find((b) => b.textContent === 'Valider').click();
      document.getElementById('sg-sign-and-date').click(); }""")
    expect(page.get_by_alt_text("Date à poser")).to_have_count(1)
    page.wait_for_timeout(300)
    expect(page.locator(BLOCK)).to_have_count(2)
    assert _held(page, tmp_path) == ([10], 0)


def test_a_field_gets_the_second_in_its_frame(page, ui, tmp_path):
    _start(page, ui, forms.signature_pdf(), "champ.pdf", 1)
    _lay(page, ui, "Moi", False)
    # by the keyboard: on this small page the block that waits covers the field
    page.locator("#form-layer").get_by_role("button", name="Signer : signature").press("Enter")
    dialog = page.get_by_role("dialog", name="Signature")
    dialog.get_by_role("radio", name="Pro").click()
    dialog.get_by_role("button", name="Poser la signature seule").click()
    _waiting(page, 20, False)
    assert _held(page, tmp_path)[0] == [10]
    block = page.get_by_alt_text("Signature à poser").bounding_box()
    field = page.locator("#form-layer").get_by_role("button", name="Signer : signature").bounding_box()
    assert block["x"] >= field["x"] - 2 and block["y"] >= field["y"] - 2
    assert block["x"] + block["width"] <= field["x"] + field["width"] + 2
    assert block["y"] + block["height"] <= field["y"] + field["height"] + 2


def test_an_image_waiting_keeps_its_behaviour(page, ui, tmp_path):
    _start(page, ui)
    with page.expect_file_chooser() as chooser:
        ui.open_task(page, "Ajouter")
        page.locator("#tool-image").click()
    chooser.value.set_files({"name": "i.png", "mimeType": "image/png", "buffer": _png(90)})
    expect(page.get_by_alt_text("Image à poser")).to_have_count(1)
    _lay(page, ui, "Moi", False)
    _waiting(page, 10, False)
    assert _held(page, tmp_path) == ([], 0)  # replaced, never written
