"""Step 48, rule of the box « Garder cette signature pour les prochaines fois » (defect B02 of round 1,
closed as a category): the box is ticked by the window next to the kept signature, and that tick stands
for the kept signature only (« Utiliser cette signature »). A new signature validated on the page is
kept only when the user ticked the box himself, whatever the gesture that made it.

Every way the window makes a new signature is gone through here, the kept signature in place: a stroke,
an ink or a thickness changed, a name typed then « Valider » or Entrée, a font or an ink of the name
changed, an image by « Choisir une image » or by « Valider » of the window, the tab changed before
« Valider ». None of them replaces the kept signature. Then the other half of the rule: the user ticks
the box himself after the gesture, and the new signature is added to the kept one (step 79). The window takes no
dropped file (a file dropped on the page opens a PDF, core.js), so no way by drop exists to go through.

The kept signature is the PNG of the fixtures (e03_pdfs.png_alpha), laid by the route as the window
would; the store is the folder of the preferences of the test (fixture _preferences_file).
"""

from __future__ import annotations

import base64
import json

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs

KEEP = "Garder cette signature pour les prochaines fois"
BLOCK = ".e03-image"


def _png(color) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 40), True)
    pix.clear_with(0)
    pix.set_rect(pymupdf.IRect(10, 10, 70, 30), (*color, 255))
    return pix.tobytes("png")


def _stroke(page, dialog):
    box = dialog.get_by_label("Cadre de dessin").bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.2, box["y"] + box["height"] * 0.5)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.3, steps=4)
    page.mouse.move(box["x"] + box["width"] * 0.8, box["y"] + box["height"] * 0.6, steps=4)
    page.mouse.up()


def _footer_valider(dialog):
    dialog.locator(".dlg-f").get_by_role("button", name="Valider").click()


def _image_by(page, dialog, click):
    with page.expect_file_chooser() as chooser:
        click()
    chooser.value.set_files(files=[{"name": "tiers.png", "mimeType": "image/png", "buffer": _png((200, 0, 0))}])


def _fonts(page):
    return page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]


# Each way: (tab opened, gesture that begins the signature, whether the box shows unticked after it,
# gesture that turns it into a block). The box must never keep the tick of the window for a new one.

def _draw_stroke(page, dialog):
    _stroke(page, dialog)


def _draw_ink(page, dialog):
    dialog.get_by_role("button", name="Encre noire").click()


def _draw_thickness(page, dialog):
    dialog.get_by_label("Épaisseur").fill("8")


def _typed_name(page, dialog):
    dialog.get_by_label("Nom", exact=True).press_sequentially("Paul Tiers")


def _typed_font(page, dialog):
    if len(_fonts(page)) < 2:
        pytest.skip("fewer than two handwriting fonts installed")
    select = dialog.get_by_label("Police")
    options = select.locator("option").evaluate_all("(os) => os.map((o) => o.value)")
    current = select.input_value()
    select.select_option(next(v for v in options if v != current))


def _typed_ink(page, dialog):
    dialog.get_by_role("button", name="Encre noire").click()


def _finish_draw(page, dialog):
    _stroke(page, dialog)
    _footer_valider(dialog)


def _finish_typed(page, dialog):
    name = dialog.get_by_label("Nom", exact=True)
    if not name.input_value():
        name.press_sequentially("Paul Tiers")
    _footer_valider(dialog)


def _finish_typed_enter(page, dialog):
    dialog.get_by_label("Nom", exact=True).press("Enter")


def _finish_image_pick(page, dialog):
    _image_by(page, dialog, lambda: dialog.get_by_role("button", name="Choisir une image").click())


def _finish_image_footer(page, dialog):
    _image_by(page, dialog, lambda: _footer_valider(dialog))


def _nothing(page, dialog):
    pass


def _tab_to_image(page, dialog):
    tab = dialog.get_by_role("tab", name="Image", exact=True)
    tab.click()
    expect(tab).to_have_attribute("aria-selected", "true")


WAYS = [
    pytest.param("Dessiner", _draw_stroke, True, lambda page, dialog: _footer_valider(dialog), id="stroke"),
    pytest.param("Dessiner", _draw_ink, True, _finish_draw, id="ink-of-the-drawing"),
    pytest.param("Dessiner", _draw_thickness, True, _finish_draw, id="thickness"),
    pytest.param("Saisir son nom", _typed_name, True, _finish_typed, id="name-then-valider"),
    pytest.param("Saisir son nom", _typed_name, True, _finish_typed_enter, id="name-then-entree"),
    pytest.param("Saisir son nom", _typed_font, True, _finish_typed, id="font-of-the-name"),
    pytest.param("Saisir son nom", _typed_ink, True, _finish_typed, id="ink-of-the-name"),
    pytest.param("Image", _nothing, False, _finish_image_pick, id="choisir-une-image"),
    pytest.param("Image", _nothing, False, _finish_image_footer, id="valider-of-the-image-tab"),
    # the tab changed is no gesture on a signature: the box shows the tick of the window, which
    # still never keeps the image made then
    pytest.param("Dessiner", _tab_to_image, False, _finish_image_footer, id="tab-changed"),
]


def _keep_by_api(page, folder):
    png = "data:image/png;base64," + base64.b64encode(e03_pdfs.png_alpha()).decode("ascii")
    answer = page.evaluate("(png) => Editor.api('/api/signature-gardee', {json: {kind: 'draw', width: 120,"
                           " height: 60, png}})", png)
    assert answer["signature"]["kind"] == "draw"
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    return (folder / "signature_gardee.png").read_bytes()


def _validate_block(page):
    expect(page.locator(BLOCK)).to_have_count(1)
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")


def _open_window(page, ui, tab, need_fonts):
    ui.open_bytes(page, "tiers.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "tiers.pdf", 3)
    if need_fonts and not _fonts(page):
        pytest.skip("no handwriting font installed")
    dialog = ui.signature_tab(page, tab)
    expect(dialog.get_by_role("group", name="Signature gardée")).to_be_visible()
    box = dialog.get_by_label(KEEP)
    expect(box).to_be_checked()  # the tick of the window, next to the kept signature
    return dialog, box


@pytest.mark.parametrize("tab, begin, unticked, finish", WAYS)
def test_no_way_of_making_a_new_signature_keeps_it_on_the_tick_of_the_window(
        page, ui, _preferences_file, tab, begin, unticked, finish):
    folder = _preferences_file.parent
    kept_png = _keep_by_api(page, folder)
    dialog, box = _open_window(page, ui, tab, tab == "Saisir son nom")
    begin(page, dialog)
    if unticked:
        expect(box).not_to_be_checked()
    finish(page, dialog)
    expect(dialog).to_have_count(0)
    _validate_block(page)
    stored = json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))
    assert stored["kind"] == "draw" and (folder / "signature_gardee.png").read_bytes() == kept_png, (
        "a new signature replaced the kept one on the tick of the window", stored["kind"])


@pytest.mark.parametrize("tab, finish", [
    pytest.param("Image", _finish_image_footer, id="valider-of-the-image-tab"),
    pytest.param("Dessiner", _finish_draw, id="stroke"),
])
def test_the_users_own_tick_keeps_the_new_signature(page, ui, _preferences_file, tab, finish):
    folder = _preferences_file.parent
    kept_png = _keep_by_api(page, folder)
    dialog, box = _open_window(page, ui, tab, False)
    if tab == "Dessiner":
        _stroke(page, dialog)
        expect(box).not_to_be_checked()
        box.check()
    else:
        # the user takes the tick of the window off and gives it back: his own tick now
        box.uncheck()
        box.check()
    finish(page, dialog)
    expect(box).to_have_count(0)
    _validate_block(page)
    assert (folder / "signature_gardee.png").read_bytes() == kept_png
    kept = page.evaluate("Editor.api('/api/signature-gardee/liste')")["signatures"]
    assert [s["kind"] for s in kept] == ["image" if tab == "Image" else "draw", "draw"]
