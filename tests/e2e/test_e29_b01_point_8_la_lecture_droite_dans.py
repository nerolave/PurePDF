"""Step 29, B01 (recette 29, point 8): the text of a field posed in « Préparer » on a turned page
reads upright on the screen, in « Remplir » as in Edge.

A text field is drawn wide on the screen on a page turned 90 or 270 degrees (the page 0, not
turned, is the reference the same measure is checked on), a value is typed in « Remplir », and the
document is saved. The judgement is made on captures: the pixels that the value changes (a capture
without the value against a capture with it, at the same place) have a bounding box wider than
high, as a line of text read upright; a text turned with the page would give a box higher than
wide.

In Edge, the two captures are those of two saved files of the same name in two folders, one saved
before the value was typed and one after (the name shows in the bar of Edge). In « Remplir », they
are the zone of the control before and after the value.

What this does not prove: the look in Acrobat (not on the station).
"""

from __future__ import annotations

import os

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
VALUE = "Droit droit droit"


def _mode(page, name):
    return page.locator(MODE).get_by_role("button", name=name, exact=True)


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return box["x"] + x * s, box["y"] + y * s


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    # a second save shows the same message: the file itself is waited for
    for _ in range(100):
        if path.exists():
            return
        page.wait_for_timeout(100)
    raise RuntimeError(f"precondition: the file {path} is saved")


def _one_page(number):
    """The page `number` of the fixture of turned pages, alone (Edge then shows one sheet)."""
    doc = pymupdf.open(stream=e29_pdfs.rotated_pages_pdf(), filetype="pdf")
    rotation = doc[number].rotation
    doc.select([number])
    if doc[0].rotation != rotation:
        raise RuntimeError(f"precondition: the page keeps its turn of {rotation} degrees")
    return doc.tobytes(), rotation


def _changed_box(before: bytes, after: bytes, clip=None):
    """Bounding box (width, height, count) of the pixels that differ between two captures."""
    a, b = pymupdf.Pixmap(before), pymupdf.Pixmap(after)
    if (a.width, a.height, a.n) != (b.width, b.height, b.n):
        raise RuntimeError("precondition: two captures of the same size")
    da, db, n, w, h = a.samples, b.samples, a.n, a.width, a.height
    x0, y0, x1, y1 = clip if clip else (0, 0, w, h)
    xs, ys = [], []
    for y in range(max(0, int(y0)), min(h, int(y1))):
        row = y * w * n
        for x in range(max(0, int(x0)), min(w, int(x1))):
            i = row + x * n
            if abs(da[i] - db[i]) + abs(da[i + 1] - db[i + 1]) + abs(da[i + 2] - db[i + 2]) > 120:
                xs.append(x)
                ys.append(y)
    if not xs:
        return 0, 0, 0
    return max(xs) - min(xs) + 1, max(ys) - min(ys) + 1, len(xs)


def _upright(box):
    width, height, count = box
    return count > 30 and width > 2 * height


@pytest.mark.skipif(os.environ.get("EDITOR_TEST_EDGE") != "1",
                    reason="Microsoft Edge shows the saved file only with EDITOR_TEST_EDGE=1")
@pytest.mark.parametrize("number", [0, 1, 3])
def test_the_value_of_a_field_on_a_turned_page_reads_upright_in_remplir_and_in_edge(
        page, ui, tmp_path, browser, chromium_launcher, number):
    data, rotation = _one_page(number)
    ui.open_bytes(page, "tourne.pdf", data)
    ui.wait_open(page, "tourne.pdf", 1)
    if page.evaluate("Editor.state.doc.pages[0].rotation") != rotation:
        raise RuntimeError(f"precondition: the page opened turned {rotation} degrees")
    ui.open_task(page, "Formulaire")
    _mode(page, "Préparer").click()
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()
    a, b = _at(page, 80, 120), _at(page, 300, 150)
    page.mouse.move(*a)
    page.mouse.down()
    page.mouse.move(*b, steps=8)
    page.mouse.up()
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")

    # « Remplir »: the zone of the control, without then with the value
    _mode(page, "Remplir").click()
    control = page.locator('#form-layer .e08f-field[aria-label="Texte1"]')
    expect(control).to_be_visible()
    shown = control.bounding_box()
    if not shown["width"] > shown["height"] * 3:
        raise RuntimeError(f"precondition: the field is drawn wide on the screen, read {shown}")
    clip = {"x": shown["x"] - 4, "y": shown["y"] - 4, "width": shown["width"] + 8, "height": shown["height"] + 8}
    empty_dir, filled_dir = tmp_path / "vide", tmp_path / "rempli"
    empty_dir.mkdir()
    filled_dir.mkdir()
    _save_as(page, empty_dir / "tourne.pdf")
    page.mouse.move(5, 5)
    empty_shot = page.screenshot(clip=clip)
    control.fill(VALUE)
    page.keyboard.press("Enter")
    page.wait_for_function(
        "(v) => Editor.api('/api/overlay/fields').then(d => d.fields.some(f => f.name === 'Texte1' && f.value === v))",
        arg=VALUE)
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.wait_for_timeout(600)
    filled_shot = page.screenshot(clip=clip)
    in_app = _changed_box(empty_shot, filled_shot)
    _save_as(page, filled_dir / "tourne.pdf")
    saved = pymupdf.open(filled_dir / "tourne.pdf")
    if next(saved[0].widgets()).field_value != VALUE:
        raise RuntimeError("precondition: the saved file holds the value typed")

    # Edge: the same file without then with the value, the same name in the bar
    edge = chromium_launcher(browser.browser_type, channel="msedge", headless=True)
    shots = []
    try:
        for folder in (empty_dir, filled_dir):
            tab = edge.new_page(viewport={"width": 1280, "height": 900})
            tab.goto((folder / "tourne.pdf").as_uri())
            tab.wait_for_timeout(3000)
            shots.append(tab.screenshot(path=str(tmp_path / f"edge-{folder.name}-{number}.png")))
            tab.close()
    finally:
        edge.close()
    in_edge = _changed_box(*shots)

    assert _upright(in_app), (
        f"page turned {rotation}: in Remplir the value does not read upright (changed box w, h, n = {in_app})")
    assert _upright(in_edge), (
        f"page turned {rotation}: in Edge the value does not read upright (changed box w, h, n = {in_edge})")
