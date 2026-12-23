"""Step 08, point 22 (end) in Chromium: signature field, push button, JavaScript (lot D2).

A signature field of the page is drawn on its rectangle, light blue like the
fields; a click opens the menu of « Signature » and the signature chosen
(drawn, or a typed name) is posed in the frame of the field, read back by
pymupdf after « Enregistrer sous ». A push button is shown inert: visible,
grey, out of the order of Tab, a click changes nothing. A file with JavaScript
never runs it (a format and a calculation do not apply) and the page tells it
once per opened document, in French, a warning; a file without it says nothing.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

BLOCK = ".e03-image"
SIG_RECT = pymupdf.Rect(50, 120, 250, 180)
# Since step 30 the Editor applies a standard format itself (recette 30, point 10 and point 22,
# demand of the human of 2026-11-20): the warning says the calculations only stay undone.
JS_TEXT = ("Ce PDF contient du JavaScript\u00a0: il reste bloqué tant que vous ne l'activez pas "
           "(bandeau en haut du document, ou « Protection »).")


def _open(page, ui, data, name="formulaire.pdf"):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 0")


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def _stroke(page, canvas, points):
    box = canvas.bounding_box()
    xs = [(box["x"] + box["width"] * px, box["y"] + box["height"] * py) for px, py in points]
    page.mouse.move(*xs[0])
    page.mouse.down()
    for x, y in xs[1:]:
        page.mouse.move(x, y, steps=4)
    page.mouse.up()


def _js_warnings(page):
    return page.locator(".message.warning", has_text="Ce PDF contient du JavaScript")


def _js_told(page, times):
    """Since step 11 a message repeated keeps one line with its count (data-count):
    the warning told `times` times is one line counting `times`."""
    expect(_js_warnings(page)).to_have_count(1)
    expect(_js_warnings(page)).to_have_attribute("data-count", str(times))


def test_signature_field_shown_on_its_rectangle_and_light_blue(page, ui):
    _open(page, ui, f.signature_pdf())
    sig = page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: signature")
    expect(sig).to_be_visible()
    img = page.locator("#page-image").bounding_box()
    scale = img["width"] / 595
    box = sig.bounding_box()
    want = (img["x"] + 50 * scale, img["y"] + 120 * scale, 200 * scale, 60 * scale)
    got = (box["x"], box["y"], box["width"], box["height"])
    assert all(abs(a - b) <= 2 for a, b in zip(got, want)), (got, want)
    colour = sig.evaluate("e => getComputedStyle(e).backgroundColor")
    assert colour.startswith("rgba(220, 233, 252"), colour


def test_click_on_the_signature_field_poses_a_drawing_in_its_frame(page, ui, tmp_path):
    _open(page, ui, f.signature_pdf())
    page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: signature").click()
    tabs = page.get_by_role("dialog", name="Signature").get_by_role("tab")
    expect(tabs).to_have_text(["Image", "Dessiner", "Saisir son nom"])
    dialog = ui.signature_tab(page, "Dessiner", opened=True)
    _stroke(page, dialog.get_by_label("Cadre de dessin"), [(0.1, 0.5), (0.4, 0.2), (0.6, 0.8), (0.9, 0.4)])
    dialog.get_by_role("button", name="Poser la signature seule").click()
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature dessinée"
    target = tmp_path / "signe.pdf"
    _save_as(page, target)
    p = pymupdf.open(target)[0]
    rects = p.get_image_rects(p.get_images()[0][0])
    assert len(rects) == 1
    assert pymupdf.Rect(SIG_RECT.x0 - 1, SIG_RECT.y0 - 1, SIG_RECT.x1 + 1, SIG_RECT.y1 + 1).contains(rects[0]), rects
    assert rects[0].width > 190 or rects[0].height > 58, rects  # fitted to the frame, not smaller


def test_click_on_the_signature_field_poses_a_typed_name_in_its_frame(page, ui, tmp_path):
    _open(page, ui, f.signature_pdf())
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: signature").click()
    dialog = ui.signature_tab(page, "Saisir son nom", opened=True)
    dialog.get_by_label("Nom", exact=True).fill("Jeanne Martin")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    target = tmp_path / "nom.pdf"
    _save_as(page, target)
    p = pymupdf.open(target)[0]
    spans = [pymupdf.Rect(s["bbox"]) for b in p.get_text("dict")["blocks"] for line in b.get("lines", [])
             for s in line["spans"] if "Jeanne" in s["text"]]
    assert spans, p.get_text()
    frame = pymupdf.Rect(SIG_RECT.x0 - 2, SIG_RECT.y0 - 2, SIG_RECT.x1 + 2, SIG_RECT.y1 + 2)
    assert frame.contains(spans[0]), spans


def test_push_button_is_shown_inert(page, ui):
    _open(page, ui, f.button_pdf())
    layer = page.locator("#form-layer")
    button = layer.locator('.e08f-button[data-kind="button"]')
    expect(button).to_be_visible()
    expect(button).to_have_text("Envoyer")
    expect(button).to_have_attribute("aria-disabled", "true")
    assert button.evaluate("e => e.tabIndex") == -1
    layer.get_by_label("nom", exact=True).click()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.closest('.e08f-button')") is None
    messages = page.locator(".message").count()
    # aria-disabled: Playwright would wait for it to be enabled; the mouse clicks it anyway
    box = button.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(300)
    hit = page.evaluate("([x, y]) => document.elementFromPoint(x, y).className",
                        [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
    assert "e08f-button" in hit
    assert page.evaluate("Editor.state.doc.can_undo") is False
    assert page.locator(".message").count() == messages
    expect(page.get_by_role("dialog")).to_have_count(0)


def test_javascript_never_run_and_told_once_per_opened_document(page, ui):
    _open(page, ui, f.javascript_calc_pdf(), name="calcul.pdf")
    _js_told(page, 1)
    expect(_js_warnings(page)).to_have_text(JS_TEXT)
    layer = page.locator("#form-layer")
    montant = layer.get_by_label("montant")
    montant.fill("3")
    montant.press("Enter")
    page.wait_for_function("Editor.state.doc && Editor.state.doc.can_undo")
    fields = {x["name"]: x for x in page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")}
    # AFNumber_Format(2, 0) applied by the Editor since step 30 (recette 30, points 10 and 22):
    # 3.00; the calculation of total still never runs
    assert fields["montant"]["value"] == "3.00" and fields["total"]["value"] == ""
    expect(layer.get_by_label("total")).to_have_value("")
    # an undo replaces the document object but not the opening: still told once
    page.locator("#page-image").click(position={"x": 300, "y": 700})
    page.keyboard.press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")
    page.wait_for_timeout(300)
    _js_told(page, 1)
    # a new opening of a file with JavaScript tells it again, once
    _open(page, ui, f.javascript_pdf(), name="ouverture.pdf")
    _js_told(page, 2)
    page.wait_for_timeout(300)
    _js_told(page, 2)


def test_a_file_without_javascript_says_nothing(page, ui):
    _open(page, ui, f.kinds_pdf())
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")
    page.wait_for_timeout(300)
    expect(_js_warnings(page)).to_have_count(0)
