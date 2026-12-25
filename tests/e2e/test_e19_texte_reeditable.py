"""Step 19 from the page: the texts of the editor stay editable (recette 19, points 1 to 14).

The page is driven as a user does: Texte, a click on the page, typing, Valider; then the
hover, a click that reopens the case, a direct drag, « Supprimer » and the key Suppr,
Ctrl+Z and Ctrl+Y, a rotation of the page, Enregistrer sous and the reopening. The
texts are read back by /api/textlayer/list (the list the page itself reads). With
EDITOR_TEST_EDGE=1 the saved file is shown by Microsoft Edge (model: edge_pdf of
tests/e2e/test_e13_protection_page.py). Captures go to EDITEUR_PDF_CAPTURES, by
default a folder captures of the temporary folder of the test.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs

BLOCK = ".e03-text"
AREA = "Texte à ajouter"
FORMAT = '#side [role=toolbar][aria-label="Mise en forme du texte"]'
HOVER = ".e19-hover"
REFUSED = "Ce texte a été ajouté avec l'outil « Texte »"


def _captures(tmp_path) -> Path:
    folder = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _open(page, ui, data=None, name="e19.pdf", pages=3):
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)


def _go(page, number):
    page.locator(f'.thumb[data-page="{number}"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", str(number))


def _objects(page):
    return page.evaluate("Editor.api('/api/textlayer/list', {json: {}}).then(d => d.objects)")


def _doc(page):
    return page.evaluate("Editor.state.doc")


def _click_at(page, fx, fy):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)


def _add(page, ui, text, fx=0.25, fy=0.3, bold=False):
    ui.command(page, "Texte").click()
    _click_at(page, fx, fy)
    expect(page.locator(BLOCK)).to_be_visible()
    page.get_by_label(AREA).fill(text)
    page.get_by_label("Taille").fill("24")
    page.get_by_label("Couleur", exact=True).fill("#c81e1e")
    if bold:
        page.locator(FORMAT).get_by_role("button", name="Gras").click()
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")


def _one(page, text):
    found = [o for o in _objects(page) if o["editable"] and o["settings"]["text"] == text]
    assert len(found) == 1, (text, _objects(page))
    return found[0]


def _shown_box(page, obj):
    """The rectangle of ``obj`` on the screen (client pixels of #page-image)."""
    info = page.evaluate(f"Editor.state.doc.pages[{obj['page']}]")
    r = pymupdf.Rect(obj["rect"]) * ~pymupdf.Matrix(*info["derotation"])
    r.normalize()
    img = page.locator("#page-image").bounding_box()
    s = img["width"] / info["width"]
    return (img["x"] + r.x0 * s, img["y"] + r.y0 * s, img["x"] + r.x1 * s, img["y"] + r.y1 * s)


def _centre(page, obj):
    x0, y0, x1, y1 = _shown_box(page, obj)
    return (x0 + x1) / 2, (y0 + y1) / 2


def _hover(page, obj):
    page.mouse.move(5, 5)
    x, y = _centre(page, obj)
    page.mouse.move(x - 2, y)
    page.mouse.move(x, y)
    expect(page.locator(HOVER)).to_be_visible()


def _hover_matches(page, obj):
    want = _shown_box(page, obj)
    got = page.locator(HOVER).bounding_box()
    got = (got["x"], got["y"], got["x"] + got["width"], got["y"] + got["height"])
    assert all(abs(a - b) <= 2 for a, b in zip(want, got)), (want, got)


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


# ---- points 1 to 3 -----------------------------------------------------------------------------

def test_validate_makes_independent_objects_with_their_history(page, ui):
    _open(page, ui)
    _add(page, ui, "Premier texte")
    _add(page, ui, "Second texte", fy=0.55, bold=True)
    _go(page, 1)
    _add(page, ui, "Autre page")
    doc = _doc(page)
    assert doc["modified"] and doc["undo_label"] == "Ajout de texte"
    objs = [o for o in _objects(page) if o["editable"]]
    assert sorted(o["settings"]["text"] for o in objs) == ["Autre page", "Premier texte", "Second texte"]
    second = _one(page, "Second texte")
    assert second["settings"]["bold"] and second["settings"]["color"] == "#c81e1e"
    first = _one(page, "Premier texte")
    page.evaluate("(b) => Editor.api('/api/textlayer/delete', {json: b})", {"page": 0, "id": second["id"]})
    assert _one(page, "Premier texte") == first and _one(page, "Autre page")


def test_hover_highlights_follows_rotation_and_not_under_another_tool(page, ui, tmp_path):
    _open(page, ui)
    _add(page, ui, "Survolé")
    obj = _one(page, "Survolé")
    _hover(page, obj)
    _hover_matches(page, obj)
    assert page.locator("#page-image").evaluate("e => getComputedStyle(e).cursor") == "pointer"
    page.screenshot(path=str(_captures(tmp_path) / "e19-survol.png"))
    ui.command(page, "Tourner à droite").click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "0")
    page.wait_for_function("Editor.state.doc.pages[0].rotation === 90")
    obj = _one(page, "Survolé")
    _hover(page, obj)
    _hover_matches(page, obj)
    ui.command(page, "Corriger le texte").click()
    page.mouse.move(5, 5)
    page.mouse.move(*_centre(page, obj))
    expect(page.locator(HOVER)).to_be_hidden()


# ---- points 4, 5 and 14 ------------------------------------------------------------------

def test_click_reopens_the_case_escape_keeps_and_valider_replaces(page, ui, tmp_path):
    _open(page, ui)
    _add(page, ui, "À retoucher", bold=True)
    obj = _one(page, "À retoucher")
    before = _doc(page)
    _hover(page, obj)
    page.mouse.click(*_centre(page, obj))
    area = page.get_by_label(AREA)
    expect(area).to_have_js_property("value", "À retoucher")
    expect(page.locator(FORMAT).get_by_role("button", name="Gras")).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_label("Taille")).to_have_value("24")
    expect(page.locator(".e19-cover")).to_be_visible()
    expect(page.locator(FORMAT).get_by_role("button", name="Supprimer")).to_be_visible()
    page.screenshot(path=str(_captures(tmp_path) / "e19-case-rouverte.png"))
    page.keyboard.press("Escape")
    expect(page.locator(BLOCK)).to_have_count(0)
    after = _doc(page)
    assert (after["revision"], after["undo_label"]) == (before["revision"], before["undo_label"])
    assert _one(page, "À retoucher")["settings"] == obj["settings"]
    _hover(page, obj)
    page.mouse.click(*_centre(page, obj))
    page.get_by_label(AREA).fill("Retouché")
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte modifié.")
    assert _doc(page)["undo_label"] == "Modification du texte"
    edited = _one(page, "Retouché")
    assert edited["settings"]["bold"] and len([o for o in _objects(page) if o["editable"]]) == 1
    # the tool Texte armed, a click away from any text of the editor makes a new one
    ui.command(page, "Texte").click()
    _click_at(page, 0.6, 0.85)
    expect(page.get_by_label(AREA)).to_have_js_property("value", "")
    page.keyboard.press("Escape")


def test_tools_that_correct_text_refuse_a_text_of_the_editor(monkeypatch, make_page, server, ui):
    # the tool « Corriger le scan » arms only with the languages of the OCR (as in test_e05_corriger)
    from app.engine import ocr
    from fixtures import e05_pdfs

    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    page = make_page(server)
    _open(page, ui)
    _add(page, ui, "Intouchable")
    obj = _one(page, "Intouchable")
    revision = _doc(page)["revision"]
    for done, tool in enumerate(("Corriger le texte", "Corriger le scan")):
        ui.command(page, tool).click()
        expect(ui.command(page, tool)).to_have_attribute("aria-pressed", "true")
        page.mouse.click(*_centre(page, obj))
        refused = page.locator(".message.error", has_text=REFUSED)
        expect(refused).to_have_count(1)
        if done:  # the same message again: one line that carries the count (step 11)
            expect(refused.locator(".msg-meta")).to_have_attribute("data-count", "×2")
        page.keyboard.press("Escape")  # quits the tool (its pill)
        expect(page.locator("#tool-pill")).to_be_hidden()
    assert _doc(page)["revision"] == revision
    assert _one(page, "Intouchable")["settings"] == obj["settings"]


# ---- points 6 to 8 -------------------------------------------------------------------------

def test_direct_drag_moves_and_a_short_press_opens(page, ui, tmp_path):
    _open(page, ui)
    _add(page, ui, "Glissé")
    obj = _one(page, "Glissé")
    _hover(page, obj)
    x, y = _centre(page, obj)
    page.mouse.down()
    page.mouse.move(x + 40, y + 30)
    page.mouse.move(x + 80, y + 60)
    page.mouse.up()
    expect(page.locator(".message.success").last).to_have_text("Texte déplacé.")
    expect(page.locator(BLOCK)).to_have_count(0)
    assert _doc(page)["undo_label"] == "Déplacement du texte"
    moved = _one(page, "Glissé")
    s = page.locator("#page-image").bounding_box()["width"] / _doc(page)["pages"][0]["width"]
    assert abs(moved["settings"]["x"] - obj["settings"]["x"] - 80 / s) < 2
    assert abs(moved["settings"]["y"] - obj["settings"]["y"] - 60 / s) < 2
    _hover(page, moved)
    page.screenshot(path=str(_captures(tmp_path) / "e19-apres-deplacement.png"))
    x, y = _centre(page, moved)
    page.mouse.down()
    page.mouse.move(x + 2, y + 1)
    page.mouse.up()
    expect(page.get_by_label(AREA)).to_have_js_property("value", "Glissé")
    assert _one(page, "Glissé")["settings"]["x"] == moved["settings"]["x"]


# Fix B05 of step 32: each wait reads a state the gesture before changes. Before a deletion, after
# an undo, the document already bears « Ajout de texte » with « Suppression du texte » to redo,
# and the message « Texte supprimé. » may be the one of a deletion before: a wait on them holds
# at once, and the next key leaves while the deletion still runs.

def wait_deleted(page):
    page.wait_for_function("Editor.state.doc.undo_label === 'Suppression du texte' && !Editor.state.doc.can_redo")
    expect(page.locator(".message").last).to_have_text("Texte supprimé.")


def wait_undone(page):
    page.wait_for_function("Editor.state.doc.undo_label === 'Ajout de texte'"
                           " && Editor.state.doc.redo_label === 'Suppression du texte'")
    expect(page.locator(".message").last).to_have_text("Opération annulée : suppression du texte.")


def wait_redone(page):
    page.wait_for_function("Editor.state.doc.undo_label === 'Suppression du texte' && !Editor.state.doc.can_redo")
    expect(page.locator(".message").last).to_have_text("Opération rétablie : suppression du texte.")


def test_delete_by_button_and_key_then_undo_and_redo(page, ui):
    _open(page, ui)
    _add(page, ui, "Supprimable")
    obj = _one(page, "Supprimable")
    _hover(page, obj)
    page.mouse.click(*_centre(page, obj))
    page.locator(FORMAT).get_by_role("button", name="Supprimer").click()
    expect(page.locator(".message.success").last).to_have_text("Texte supprimé.")
    assert _doc(page)["undo_label"] == "Suppression du texte"
    assert not [o for o in _objects(page) if o["editable"]]
    page.keyboard.press("Control+z")
    page.wait_for_function("Editor.state.doc.undo_label === 'Ajout de texte'")
    obj = _one(page, "Supprimable")
    _hover(page, obj)
    page.mouse.click(*_centre(page, obj))
    expect(page.get_by_label(AREA)).to_be_visible()
    page.keyboard.press("Delete")  # focus in the case: a letter goes, not the text
    expect(page.locator(BLOCK)).to_have_count(1)
    # step 26: Suppr acts on the case selected by a click on its frame (its grip), no longer on
    # the focus left on the body of the page
    page.locator(BLOCK).locator(".e03-grip").click()
    expect(page.locator(BLOCK)).to_be_focused()
    page.keyboard.press("Delete")
    wait_deleted(page)
    page.keyboard.press("Control+z")
    wait_undone(page)
    page.keyboard.press("Control+y")
    wait_redone(page)
    assert not [o for o in _objects(page) if o["editable"]]
    page.keyboard.press("Control+z")
    wait_undone(page)
    _hover(page, _one(page, "Supprimable"))


# ---- points 12 and 13 -------------------------------------------------------------------------

def test_saved_and_reopened_texts_stay_editable(page, ui, tmp_path):
    _open(page, ui)
    _add(page, ui, "Enregistré")
    target = tmp_path / "e19-enregistre.pdf"
    _save_as(page, target)
    assert _one(page, "Enregistré")
    assert "Enregistré" in pymupdf.open(target)[0].get_text()
    _open(page, ui, target.read_bytes(), name="rouvert.pdf")
    obj = _one(page, "Enregistré")
    _hover(page, obj)
    page.mouse.click(*_centre(page, obj))
    expect(page.get_by_label(AREA)).to_have_js_property("value", "Enregistré")
    expect(page.get_by_label("Taille")).to_have_value("24")


def _forged(data: bytes, key: str) -> bytes:
    doc = pymupdf.open(stream=data, filetype="pdf")
    for x, _n, r, _b in doc[0].get_xobjects():
        if r == 0 and doc.xref_get_key(x, "EditeurPDFTexte")[0] == "string":
            doc.xref_set_key(x, "EditeurPDFTexte", pymupdf.get_pdf_str(key))
    out = doc.tobytes()
    doc.close()
    return out


def test_font_missing_and_forged_key_at_reopening(page, ui, tmp_path):
    _open(page, ui)
    _add(page, ui, "Police absente")
    target = tmp_path / "e19-police.pdf"
    _save_as(page, target)
    data = target.read_bytes()
    key = json.loads(next(pymupdf.open(stream=data, filetype="pdf").xref_get_key(x, "EditeurPDFTexte")[1]
                          for x, _n, r, _b in pymupdf.open(stream=data, filetype="pdf")[0].get_xobjects()
                          if r == 0))
    missing = _forged(data, json.dumps({**key, "font": "win:absente-e19.ttf", "font_name": "Absente"}))
    _open(page, ui, missing, name="police.pdf")
    obj = _one(page, "Police absente")
    _hover(page, obj)
    page.mouse.click(*_centre(page, obj))
    expect(page.locator(".e19-missing")).to_contain_text("La police « Absente » n'est pas installée sur ce PC")
    page.keyboard.press("Escape")
    _open(page, ui, _forged(data, "{illisible"), name="abime.pdf")
    expect(page.locator("#page-image")).to_have_attribute("data-page", "0")
    page.wait_for_function("document.getElementById('page-image').naturalWidth > 0")
    assert not [o for o in _objects(page) if o["editable"]]
    page.mouse.move(*_centre(page, obj))
    expect(page.locator(HOVER)).to_be_hidden()


@pytest.mark.skipif(os.environ.get("EDITOR_TEST_EDGE") != "1",
                    reason="Microsoft Edge shows the saved file only with EDITOR_TEST_EDGE=1")
def test_saved_file_shown_by_edge_at_the_last_place(page, ui, tmp_path, browser, chromium_launcher):
    _open(page, ui)
    _add(page, ui, "Vu par Edge", fx=0.2, fy=0.2)
    obj = _one(page, "Vu par Edge")
    page.evaluate("(b) => Editor.api('/api/textlayer/move', {json: b})",
                  {"page": 0, "id": obj["id"], "x": 150, "y": 420})
    page.evaluate("Editor.refresh()")
    moved = _one(page, "Vu par Edge")
    target = tmp_path / "e19-edge.pdf"
    _save_as(page, target)
    edge = chromium_launcher(browser.browser_type, channel="msedge", headless=True)
    try:
        tab = edge.new_page(viewport={"width": 1280, "height": 900})
        tab.goto(target.as_uri())
        tab.wait_for_timeout(3000)
        shot = tab.screenshot(path=str(_captures(tmp_path) / "e19-edge.png"))
    finally:
        edge.close()
    pix = pymupdf.Pixmap(shot)
    data, n, w, h = pix.samples, pix.n, pix.width, pix.height  # samples is a copy: read it once
    # the sheet shown by Edge: a white run across the middle row, on the grey of its viewer, and
    # its top where its left edge turns white while the grey beside it stays grey (not the toolbar)
    def white(x, y):
        i = (y * w + x) * n
        return data[i] > 250 and data[i + 1] > 250 and data[i + 2] > 250

    row = [x for x in range(w) if white(x, h // 2)]
    left, right = row[0], row[-1]
    top = next(y for y in range(h) if white(left + 2, y) and not white(left - 3, y))
    s = (right - left + 1) / pymupdf.open(target)[0].rect.width
    r = moved["rect"]
    zone = (left + r[0] * s - 4, top + r[1] * s - 4, left + r[2] * s + 4, top + r[3] * s + 4)
    inside = outside = 0
    for i in range(0, len(data), n):
        x, y = i // n % w, i // n // w
        if not (left <= x <= right and top <= y):
            continue  # outside the sheet: the viewer's own marks (its logo is red)
        if data[i] > 150 and data[i + 1] < 90 and data[i + 2] < 90:
            if zone[0] <= x <= zone[2] and zone[1] <= y <= zone[3]:
                inside += 1
            else:
                outside += 1
    assert inside > 30 and outside <= 5, (inside, outside, zone, (left, top, right))
    words = {w[4]: w for w in pymupdf.open(target)[0].get_text("words")}
    assert abs(words["Vu"][0] - moved["settings"]["x"]) < 2 and abs(words["Vu"][1] - 420) < 3
