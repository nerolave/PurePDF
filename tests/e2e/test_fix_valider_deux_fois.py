"""Review of the page, finding 4 (signature and « Cocher »): a double click or a held key on
« Valider » of a signature, or on « Écrire les marques », ran the write twice.

Nothing marked the write as running: the second click found the same block (or the same marks)
while the first request was on its way, and sent it again. Two identical signatures were written
one over the other, two steps of the history for what looks like one.

Expected: while a write is on its way, the same gesture does nothing; one request, one step.
"""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs
from fixtures import e08_cocher_pdfs as fc

BLOCK = ".e03-image"


def _slow(page, path):
    """Delay the replies of `path` and count the requests sent to it."""
    sent = []
    page.on("request", lambda r: sent.append(r.url) if r.url.endswith(path) and r.method == "POST" else None)

    def handler(route):
        time.sleep(0.4)
        route.continue_()

    page.route("**" + path, handler)
    return sent


def _open(page, ui):
    ui.open_bytes(page, "signature.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "signature.pdf", 3)


def _once(page, sent, label):
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    page.wait_for_timeout(800)  # a second request, if any, has left by now
    assert len(sent) == 1, sent
    assert page.evaluate("Editor.state.doc.undo_label") == label
    page.keyboard.press("Control+z")
    page.wait_for_function("Editor.state.doc.can_undo === false")


def _draw(page, ui):
    dialog = ui.signature_tab(page, "Dessiner")
    box = dialog.get_by_label("Cadre de dessin").bounding_box()
    points = [(0.1, 0.5), (0.3, 0.3), (0.5, 0.6), (0.7, 0.4), (0.9, 0.5)]
    xs = [(box["x"] + box["width"] * px, box["y"] + box["height"] * py) for px, py in points]
    page.mouse.move(*xs[0])
    page.mouse.down()
    for x, y in xs[1:]:
        page.mouse.move(x, y, steps=4)
    page.mouse.up()
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)
    expect(page.locator(BLOCK)).to_be_visible()


def test_a_double_click_on_valider_writes_a_drawn_signature_once(page, ui):
    _open(page, ui)
    _draw(page, ui)
    sent = _slow(page, "/api/overlay/signature-drawing")
    page.locator(BLOCK).get_by_role("button", name="Valider").dblclick()
    _once(page, sent, "Ajout d'une signature dessinée")


def test_ctrl_enter_pressed_twice_writes_a_drawn_signature_once(page, ui):
    _open(page, ui)
    _draw(page, ui)
    sent = _slow(page, "/api/overlay/signature-drawing")
    page.keyboard.down("Control")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    page.keyboard.up("Control")
    _once(page, sent, "Ajout d'une signature dessinée")


def test_a_double_click_on_valider_writes_an_image_signature_once(page, ui):
    _open(page, ui)
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "s.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()}])
    expect(page.locator(BLOCK)).to_be_visible()
    sent = _slow(page, "/api/overlay/image")
    page.locator(BLOCK).get_by_role("button", name="Valider").dblclick()
    _once(page, sent, "Ajout d'une signature")


def test_a_double_click_on_valider_writes_a_typed_signature_once(page, ui):
    _open(page, ui)
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    dialog = ui.signature_tab(page, "Saisir son nom")
    dialog.get_by_label("Nom", exact=True).fill("Jeanne Martin")
    expect(dialog.get_by_label("Aperçu")).to_have_text("Jeanne Martin")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)
    expect(page.get_by_label("Nom à poser")).to_have_text("Jeanne Martin")
    sent = _slow(page, "/api/overlay/signature-text")
    page.locator(BLOCK).get_by_role("button", name="Valider").dblclick()
    _once(page, sent, "Ajout d'une signature tapée")


def test_a_double_click_on_ecrire_writes_the_marks_of_cocher_once(page, ui):
    ui.open_bytes(page, "nature.pdf", fc.form_pdf())
    ui.wait_open(page, "nature.pdf", 3)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.command(page, "Cocher").click()
    bar = page.get_by_role("group", name="Outil Cocher")
    expect(bar).to_be_visible()
    _kind, (cx, cy), side = fc.BOXES[0][0]
    slot = page.locator('.page-slot[data-page="0"]').bounding_box()
    s = slot["width"] / fc.WIDTH
    page.mouse.click(slot["x"] + (cx + side / 2 + 3) * s, slot["y"] + (cy - 2) * s)
    expect(page.locator(".e08c-mark")).to_have_count(1)
    sent = _slow(page, "/api/cocher/write")
    bar.get_by_role("button", name="Écrire les marques").dblclick()
    expect(page.locator(".message.success").last).to_contain_text("1 marque écrite")
    page.wait_for_timeout(800)
    assert len(sent) == 1, sent
    dots = page.evaluate("Editor.api('/api/cocher/drawings/0').then(r => r.drawings.filter(d => d.type === 'f'))")
    assert len(dots) == 1
    page.keyboard.press("Control+z")
    page.wait_for_function("Editor.state.doc.can_undo === false")
