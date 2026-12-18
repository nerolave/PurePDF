"""Step 48, « Signature gardée », from the page (Chromium): the window « Signature » offers to keep
the signature validated (a check box, unticked the first time); kept, it is proposed first at the
next opening, also after the page is loaded again, placed at its last size by « Utiliser cette
signature », and removed with its files by « Oublier cette signature ». The box, ticked next to
the kept signature, is unticked by a new signature begun: one made for someone else never
replaces the kept one unless the box is ticked again for it. A signature field « Signer ici »
shows the same window with the kept signature first: nothing is signed without the click on
« Utiliser » then « Valider ». « Signer et dater » lays the kept signature and the date of the
day under it, to validate, undone by one Ctrl+Z; without a kept signature it says what to do.
A damaged store or one that cannot be written never blocks the window nor the signature.

The negative control of the recipe: without the kept signature (signature_gardee.js or its
route removed), these tests fall.

The signatures are strokes drawn here, a name typed, or a PNG built by the fixtures; the store is
the folder of the preferences of the test (fixture _preferences_file), never the real one.
"""

from __future__ import annotations

import base64
import json
import shutil
import time

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs
from fixtures import e08_formulaires_pdfs as forms

BLOCK = ".e03-image"
KEEP = "Garder cette signature pour les prochaines fois"


def _open(page, ui, name="signature.pdf", data=None, pages=3):
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)


def _stroke(page, canvas, points):
    box = canvas.bounding_box()
    xs = [(box["x"] + box["width"] * px, box["y"] + box["height"] * py) for px, py in points]
    page.mouse.move(*xs[0])
    page.mouse.down()
    for x, y in xs[1:]:
        page.mouse.move(x, y, steps=4)
    page.mouse.up()


def _draw(page, ui, keep: bool | None = None):
    """Draw strokes in the window, tick or untick « Garder » when asked, validate the window."""
    dialog = ui.signature_tab(page, "Dessiner")
    _stroke(page, dialog.get_by_label("Cadre de dessin"),
            [(0.1, 0.5), (0.3, 0.3), (0.5, 0.6), (0.7, 0.4), (0.9, 0.5)])
    if keep is not None:
        dialog.get_by_label(KEEP).set_checked(keep)
    dialog.get_by_role("button", name="Valider").click()
    expect(dialog).to_have_count(0)
    expect(page.get_by_alt_text("Signature à poser")).to_be_visible()


def _width_points(page, locator):
    box = locator.bounding_box()
    img = page.locator("#page-image").bounding_box()
    return box["width"] * page.evaluate("Editor.state.doc.pages[Editor.state.page].width") / img["width"]


def _validate_block(page):
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")


def _stored(folder):
    # the lock files <name>.lock (B16) stay and carry no data: only the files of data count;
    # the recent files (step 47) are written in the same folder at every opening
    return sorted(p.name for p in folder.iterdir()
                  if p.suffix != ".lock" and not p.name.startswith("recents")) if folder.is_dir() else []


def _a_file_in_place_of(folder):
    """The fixture makes the folder and the server may hold a file of it open for an instant (the list of
    recent files, its lock): on Windows the folder then cannot be removed, or stays pending, and a file
    cannot take its place yet. Tried again for five seconds (the proof of step 53 fell on it once)."""
    deadline = time.monotonic() + 5
    while True:
        shutil.rmtree(folder, ignore_errors=True)
        try:
            folder.write_bytes(b"a file where the folder of the preferences should be")
            return
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.1)


def _reload(page):
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    page.wait_for_function("!!Editor.state.doc")  # the document stays open in the server


def test_box_unticked_the_first_time_and_nothing_kept_without_it(page, ui, _preferences_file):
    folder = _preferences_file.parent
    _open(page, ui)
    dialog = ui.signature_tab(page, "Dessiner")
    expect(dialog.get_by_label(KEEP)).not_to_be_checked()
    expect(dialog.get_by_role("group", name="Signature gardée")).to_have_count(0)
    dialog.get_by_role("button", name="Annuler").click()
    _draw(page, ui)
    _validate_block(page)
    assert _stored(folder) == []
    dialog = ui.signature_tab(page, "Dessiner")
    expect(dialog.get_by_label(KEEP)).not_to_be_checked()
    expect(dialog.get_by_role("button", name="Utiliser cette signature")).to_have_count(0)


def test_drawn_signature_kept_proposed_after_reload_placed_at_its_last_size_then_forgotten(
        page, ui, _preferences_file, tmp_path):
    folder = _preferences_file.parent
    _open(page, ui)
    _draw(page, ui, keep=True)
    # made smaller by its handle before « Valider »: the size kept is the one on the page
    handle = page.locator(BLOCK + " .e03-resize").bounding_box()
    page.mouse.move(handle["x"] + 6, handle["y"] + 6)
    page.mouse.down()
    page.mouse.move(handle["x"] - 40, handle["y"] + 6, steps=4)
    page.mouse.up()
    placed = _width_points(page, page.get_by_alt_text("Signature à poser"))
    _validate_block(page)
    assert _stored(folder) == ["signature_gardee.json", "signature_gardee.png"]
    stored = json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))
    assert stored["kind"] == "draw" and stored["format"] == "png" and "keep" not in stored
    assert abs(stored["width"] - placed) < 1, (stored, placed)
    kept_png = (folder / "signature_gardee.png").read_bytes()
    assert pymupdf.Pixmap(kept_png).alpha  # the drawing itself, transparent background

    _reload(page)  # as a restart: the page knows nothing, the server reads the store again
    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    kept = dialog.get_by_role("group", name="Signature gardée")
    expect(kept).to_be_visible()
    expect(kept.get_by_alt_text("Signature gardée")).to_be_visible()
    use = dialog.get_by_role("button", name="Utiliser cette signature")
    expect(use).to_be_focused()
    expect(dialog.get_by_label(KEEP)).to_be_checked()
    # proposed first: above the three tabs
    assert kept.bounding_box()["y"] < dialog.get_by_role("tablist").bounding_box()["y"]
    assert page.evaluate("Editor.state.doc.can_undo") is True  # the first signature only
    undo_before = page.evaluate("Editor.state.doc.revision")
    use.click()
    expect(dialog).to_have_count(0)
    image = page.get_by_alt_text("Signature à poser")
    expect(image).to_be_visible()
    assert page.evaluate("Editor.state.doc.revision") == undo_before  # nothing written before « Valider »
    assert abs(_width_points(page, image) - stored["width"]) < 1
    _validate_block(page)
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature dessinée"
    assert (folder / "signature_gardee.png").read_bytes() == kept_png

    target = tmp_path / "deux.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    first = pymupdf.open(target)[0]
    rects = {tuple(round(v, 1) for v in r) for info in first.get_images(full=True)
             for r in first.get_image_rects(info[0])}
    rects = [pymupdf.Rect(r) for r in rects]
    assert len(rects) == 2 and all(abs(r.width - stored["width"]) < 1.5 for r in rects), rects

    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    dialog.get_by_role("button", name="Oublier cette signature").click()
    expect(dialog.get_by_role("group", name="Signature gardée")).to_have_count(0)
    expect(page.locator(".message.success").last).to_contain_text("Signature oubliée")
    assert _stored(folder) == []  # deleted at once
    expect(dialog).to_be_visible()
    expect(dialog.get_by_label(KEEP)).not_to_be_checked()
    dialog.get_by_role("button", name="Annuler").click()
    _reload(page)
    dialog = ui.signature_tab(page, "Dessiner")
    expect(dialog.get_by_role("button", name="Utiliser cette signature")).to_have_count(0)


def test_signature_field_shows_the_kept_signature_first_and_signs_nothing_alone(page, ui, _preferences_file):
    # a signature kept beforehand (the test above keeps one by the window), then the page loaded
    # again as after a restart
    png = "data:image/png;base64," + base64.b64encode(e03_pdfs.png_alpha()).decode("ascii")
    kept = page.evaluate("(png) => Editor.api('/api/signature-gardee', {json: {kind: 'draw', width: 120,"
                         " height: 60, png}})", png)
    assert kept["signature"]["kind"] == "draw"
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    ui.open_bytes(page, "champ.pdf", forms.signature_pdf())
    ui.wait_open(page, "champ.pdf", 1)
    revision = page.evaluate("Editor.state.doc.revision")
    page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    use = dialog.get_by_role("button", name="Utiliser cette signature")
    expect(use).to_be_focused()
    expect(page.locator(BLOCK)).to_have_count(0)  # the click on the field places nothing by itself
    assert page.evaluate("Editor.state.doc.revision") == revision
    use.click()
    image = page.get_by_alt_text("Signature à poser")
    expect(image).to_be_visible()
    assert page.evaluate("Editor.state.doc.revision") == revision  # still to be validated
    # fitted in the frame of the field (50, 120, 250, 180), as a signature made in the window is
    box, img = image.bounding_box(), page.locator("#page-image").bounding_box()
    s = img["width"] / 595
    shown = pymupdf.Rect((box["x"] - img["x"]) / s, (box["y"] - img["y"]) / s,
                         (box["x"] + box["width"] - img["x"]) / s, (box["y"] + box["height"] - img["y"]) / s)
    assert pymupdf.Rect(49, 119, 251, 181).contains(shown), shown
    _validate_block(page)


def test_typed_name_kept_and_placed_again_as_text(page, ui, _preferences_file):
    folder = _preferences_file.parent
    _open(page, ui)
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    dialog = ui.signature_tab(page, "Saisir son nom")
    dialog.get_by_label("Nom", exact=True).fill("Jeanne Martin")
    dialog.get_by_label(KEEP).check()
    dialog.get_by_role("button", name="Valider").click()
    _validate_block(page)
    stored = json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))
    assert stored["kind"] == "typed" and stored["text"] == "Jeanne Martin"
    _reload(page)
    ui.command(page, "Signature").click()
    page.get_by_role("dialog", name="Signature").get_by_role("button", name="Utiliser cette signature").click()
    name = page.get_by_label("Nom à poser")
    expect(name).to_have_text("Jeanne Martin")
    assert abs(_width_points(page, page.locator(BLOCK)) - stored["width"]) < 1
    _validate_block(page)
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature tapée"


def test_image_file_kept_and_placed_again(page, ui, _preferences_file):
    folder = _preferences_file.parent
    png = e03_pdfs.png_alpha()
    _open(page, ui)
    dialog = ui.signature_tab(page, "Image")
    dialog.get_by_label(KEEP).check()
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Choisir une image").click()
    chooser.value.set_files(files=[{"name": "s.png", "mimeType": "image/png", "buffer": png}])
    _validate_block(page)
    assert (folder / "signature_gardee.png").read_bytes() == png  # the file chosen, byte for byte
    assert json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))["kind"] == "image"
    _reload(page)
    ui.command(page, "Signature").click()
    page.get_by_role("dialog", name="Signature").get_by_role("button", name="Utiliser cette signature").click()
    expect(page.get_by_alt_text("Signature à poser")).to_be_visible()
    _validate_block(page)
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature"


def _keep_by_api(page, width=120, height=60):
    """A drawn signature kept beforehand, then the page loaded again as after a restart."""
    png = "data:image/png;base64," + base64.b64encode(e03_pdfs.png_alpha()).decode("ascii")
    kept = page.evaluate("([png, w, h]) => Editor.api('/api/signature-gardee', {json: {kind: 'draw', width: w,"
                         " height: h, png}})", [png, width, height])
    assert kept["signature"]["kind"] == "draw"
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")


def test_a_new_signature_unticks_the_box_and_never_replaces_the_kept_one_by_itself(page, ui, _preferences_file):
    folder = _preferences_file.parent
    _keep_by_api(page)
    kept_png = (folder / "signature_gardee.png").read_bytes()
    _open(page, ui)
    # someone else signs: a stroke in the frame unticks the box ticked for the kept signature
    dialog = ui.signature_tab(page, "Dessiner")
    box = dialog.get_by_label(KEEP)
    expect(box).to_be_checked()
    _stroke(page, dialog.get_by_label("Cadre de dessin"), [(0.2, 0.5), (0.5, 0.3), (0.8, 0.6)])
    expect(box).not_to_be_checked()
    dialog.get_by_role("button", name="Valider").click()
    _validate_block(page)
    assert (folder / "signature_gardee.png").read_bytes() == kept_png  # not replaced

    # a name typed unticks it too
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if fonts:
        dialog = ui.signature_tab(page, "Saisir son nom")
        expect(dialog.get_by_label(KEEP)).to_be_checked()
        dialog.get_by_label("Nom", exact=True).press_sequentially("Paul")
        expect(dialog.get_by_label(KEEP)).not_to_be_checked()
        dialog.get_by_role("button", name="Annuler").click()

    # another image chosen unticks it before the file dialog
    dialog = ui.signature_tab(page, "Image")
    expect(dialog.get_by_label(KEEP)).to_be_checked()
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Choisir une image").click()
    chooser.value.set_files(files=[{"name": "autre.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()}])
    _validate_block(page)
    assert json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))["kind"] == "draw"

    # ticked again by the user for the new one: kept too, beside the first one (step 79), never in its place
    dialog = ui.signature_tab(page, "Dessiner")
    _stroke(page, dialog.get_by_label("Cadre de dessin"), [(0.1, 0.4), (0.9, 0.6)])
    expect(dialog.get_by_label(KEEP)).not_to_be_checked()
    dialog.get_by_label(KEEP).check()
    _stroke(page, dialog.get_by_label("Cadre de dessin"), [(0.1, 0.7), (0.9, 0.2)])
    expect(dialog.get_by_label(KEEP)).to_be_checked()  # the user's own tick stays
    dialog.get_by_role("button", name="Valider").click()
    _validate_block(page)
    assert (folder / "signature_gardee.png").read_bytes() == kept_png
    kept = page.evaluate("Editor.api('/api/signature-gardee/liste')")["signatures"]
    assert len(kept) == 2 and kept[1]["id"] == "premiere"  # the new one first: the last used


def _today():
    import datetime
    return datetime.date.today().strftime("%d/%m/%Y")


def test_sign_and_date_without_a_kept_signature_says_what_to_do(page, ui):
    _open(page, ui)
    ui.open_task(page, "Ajouter")
    page.locator("#side").get_by_role("button", name="Signer et dater", exact=True).click()
    expect(page.locator(".message.warning").last).to_contain_text("Aucune signature n'est gardée")
    expect(page.locator(".message.warning").last).to_contain_text(KEEP)
    expect(page.locator(BLOCK)).to_have_count(0)
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_sign_and_date_lays_both_to_validate_and_one_undo_removes_both(page, ui, _preferences_file, tmp_path):
    _keep_by_api(page, 120, 60)
    _open(page, ui)
    ui.open_task(page, "Ajouter")
    button = page.locator("#side").get_by_role("button", name="Signer et dater", exact=True)
    expect(button).to_be_enabled()
    button.click()
    block = page.locator(BLOCK)
    expect(block).to_have_count(1)
    expect(block.get_by_label("Date à poser")).to_have_text(_today())  # computed at this click
    expect(block.get_by_alt_text("Signature à poser")).to_be_visible()
    assert page.evaluate("Editor.state.doc.can_undo") is False  # nothing written before « Valider »
    # the signature at its last width, the date under it
    assert abs(_width_points(page, block.get_by_alt_text("Signature à poser")) - 120) < 1
    sig_box = block.get_by_alt_text("Signature à poser").bounding_box()
    date_box = block.get_by_label("Date à poser").bounding_box()
    assert date_box["y"] >= sig_box["y"] + sig_box["height"] - 1
    block.get_by_role("button", name="Valider").click()
    expect(block).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Signature et date ajoutées.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Signature et date"

    target = tmp_path / "signe.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    first = pymupdf.open(target)[0]
    assert _today() in first.get_text() and len(first.get_images()) == 1
    (rect,) = first.get_image_rects(first.get_images()[0][0])
    words = [w for w in first.get_text("words") if w[4] == _today()]
    assert words[0][1] >= rect.y1 - 1 and abs(rect.width - 120) < 1.5  # under the signature

    page.locator("body").press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")  # one undo removed both


def test_a_damaged_store_opens_the_window_as_without_a_signature(page, ui, _preferences_file):
    folder = _preferences_file.parent
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "signature_gardee.json").write_text('{"kind": "draw", "format": "png", "width": 100, "height": 50}',
                                                  encoding="utf-8")
    (folder / "signature_gardee.png").write_bytes(b"not a png at all")
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    _open(page, ui)
    dialog = ui.signature_tab(page, "Dessiner")
    expect(dialog.get_by_label(KEEP)).not_to_be_checked()
    expect(dialog.get_by_role("group", name="Signature gardée")).to_have_count(0)
    dialog.get_by_role("button", name="Annuler").click()
    _draw(page, ui, keep=True)
    _validate_block(page)  # kept over the damaged store
    assert page.evaluate("Editor.api('/api/signature-gardee')")["signature"]["kind"] == "draw"


def test_a_store_that_cannot_be_written_says_so_and_the_signature_is_placed(page, ui, _preferences_file):
    folder = _preferences_file.parent
    folder.parent.mkdir(parents=True, exist_ok=True)
    _a_file_in_place_of(folder)
    _open(page, ui)
    _draw(page, ui, keep=True)
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.warning").last).to_contain_text("n'a pas pu être gardée sur ce PC")
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature dessinée"
