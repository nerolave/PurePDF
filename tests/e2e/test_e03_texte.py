"""Step 03 from the page: free text (recette 03, points 1 to 3, 6, 16 and 18).

The page is driven as a user does: Texte, a click on the page, typing, dragging
the block, Valider or Ctrl+Entrée, Annuler or Échap, Ctrl+Z and Ctrl+Y, then
Enregistrer sous and the written file read back by pymupdf.
"""

from __future__ import annotations

import re

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs

BLOCK = ".e03-text"
# Step 09: the formatting of the block, with Valider and Annuler, is in the panel (« Mise en forme »).
FORMAT = '#side [role=toolbar][aria-label="Mise en forme du texte"]'


def _open(page, ui, data=None, name="texte.pdf", pages=3):
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)


def _go(page, number):
    page.locator(f'.thumb[data-page="{number}"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", str(number))


def _click_page(page, fx=0.25, fy=0.3):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)


def _start_text(page, fx=0.25, fy=0.3, *, ui):
    ui.command(page, "Texte").click()
    _click_page(page, fx, fy)
    expect(page.locator(BLOCK)).to_be_visible()
    return page.get_by_label("Texte à ajouter")


def _shown_corner(page):
    """Top left corner of the text area, in points of the displayed page."""
    area = page.get_by_label("Texte à ajouter").bounding_box()
    img = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = img["width"] / width
    return (area["x"] - img["x"]) / s, (area["y"] - img["y"]) / s


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def _drag(page, locator, dx, dy):
    box = locator.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2)
    page.mouse.move(x + dx, y + dy)
    page.mouse.up()


def _validate_block(page):
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator("#doc-modified")).to_be_visible()


def test_text_tool_only_with_a_document(page, ui):
    button = ui.command(page, "Texte")
    expect(button).to_be_disabled()
    expect(ui.command(page, "Signature")).to_be_disabled()
    _open(page, ui)
    expect(button).to_be_enabled()
    expect(ui.command(page, "Signature")).to_be_enabled()


def test_text_typed_dragged_validated_and_read_back(page, ui, tmp_path):
    _open(page, ui)
    expected = {}
    for number in (0, 1, 2):
        _go(page, number)
        area = _start_text(page, ui=ui)
        area.fill(f"Bonjour page{number}\nDeuxième ligne")
        page.get_by_label("Police").select_option(label="Times")
        page.get_by_label("Taille").fill("20")
        page.get_by_label("Couleur", exact=True).fill("#1e40af")
        before = _shown_corner(page)
        _drag(page, page.locator(".e03-grip"), 60, 40)
        after = _shown_corner(page)
        assert after[0] > before[0] + 20 and after[1] > before[1] + 15
        expected[number] = after
        _validate_block(page)
        expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    target = tmp_path / "texte.pdf"
    _save_as(page, target)
    doc = pymupdf.open(target)
    for number, (sx, sy) in expected.items():
        p = doc[number]
        words = {w[4]: w for w in p.get_text("words")}
        assert {f"page{number}", "Bonjour", "Deuxième", "ligne"} <= set(words)
        corner = pymupdf.Rect(words["Bonjour"][:4]) * p.rotation_matrix
        assert abs(corner.x0 - sx) <= 2 and abs(corner.y0 - sy) <= 2, (number, corner, sx, sy)
        span = next(s for b in p.get_text("dict")["blocks"] for line in b.get("lines", [])
                    for s in line["spans"] if "Bonjour" in s["text"])
        assert "Times" in span["font"] and abs(span["size"] - 20) <= 0.5
        assert span["color"] == 0x1E40AF


def test_ctrl_enter_validates_cancel_and_escape_write_nothing(page, ui):
    _open(page, ui)
    area = _start_text(page, ui=ui)
    area.fill("Annulé")
    page.locator(FORMAT).get_by_role("button", name="Annuler", exact=True).click()
    expect(page.locator(BLOCK)).to_have_count(0)
    area = _start_text(page, ui=ui)
    area.fill("Échappé")
    page.keyboard.press("Escape")
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator("#doc-modified")).to_be_hidden()
    # nothing written in the PDF: « Annuler » only gives the closed text back (step 98, 26/B09)
    assert page.evaluate("Editor.state.doc.can_undo") is False
    expect(page.locator("#btn-undo")).to_have_attribute("title", re.compile("suppression du texte"))
    area = _start_text(page, ui=ui)
    area.fill("Par clavier")
    page.keyboard.press("Control+Enter")
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator("#doc-modified")).to_be_visible()
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout de texte"


def test_standard_font_refuses_unknown_letters_in_french(page, ui):
    _open(page, ui)
    area = _start_text(page, ui=ui)
    area.fill("Prix 20€ œuvre")
    page.get_by_label("Police").select_option(label="Helvetica")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    message = page.locator(".message.error").last
    expect(message).to_contain_text("n'a pas ces caractères : €œ")
    expect(message).to_contain_text("Retirez-les, ou choisissez une police de Windows")
    expect(page.locator(BLOCK)).to_be_visible()
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_windows_font_listed_and_writes_accents(page, ui, tmp_path):
    _open(page, ui)
    area = _start_text(page, ui=ui)
    options = page.get_by_label("Police").locator("option").all_inner_texts()
    assert options[:3] == ["Helvetica", "Times", "Courier"]
    if "Arial Regular" not in options:
        return
    page.get_by_label("Police").select_option(label="Arial Regular")
    area.fill("Œuvre 20€ Łódź Ω")
    _validate_block(page)
    target = tmp_path / "arial.pdf"
    _save_as(page, target)
    words = [w[4] for w in pymupdf.open(target)[0].get_text("words")]
    assert {"Œuvre", "20€", "Łódź", "Ω"} <= set(words)


def test_size_out_of_bounds_is_refused_in_french(page, ui):
    _open(page, ui)
    _start_text(page, ui=ui).fill("Trop grand")
    page.get_by_label("Taille").fill("500")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".message.error").last).to_have_text(
        "La taille doit être comprise entre 2 et 144 points.")
    expect(page.locator("#doc-modified")).to_be_hidden()


def test_undo_redo_follow_the_page(page, ui):
    _open(page, ui)
    _start_text(page, ui=ui).fill("Annulable")
    _validate_block(page)
    rev = page.evaluate("Editor.state.doc.revision")
    src = page.locator("#page-image").get_attribute("src")
    page.keyboard.press("Control+z")
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert page.evaluate("Editor.state.doc.revision") != rev
    assert page.locator("#page-image").get_attribute("src") != src
    assert page.evaluate("Editor.state.doc.redo_label") == "Ajout de texte"
    page.keyboard.press("Control+y")
    expect(page.locator("#doc-modified")).to_be_visible()
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout de texte"


def test_changing_page_or_zoom_keeps_one_block_and_writes_nothing(page, ui):
    _open(page, ui)
    _start_text(page, ui=ui).fill("Perdu")
    def where():
        block, img = page.locator(BLOCK).bounding_box(), page.locator("#page-image").bounding_box()
        return ((block["x"] - img["x"]) / img["width"], (block["y"] - img["y"]) / img["height"],
                img["width"])

    before = where()
    page.get_by_role("button", name="Zoom avant").click()
    expect(page.locator(BLOCK)).to_be_visible()
    after = where()
    assert after[2] > before[2] * 1.1
    assert abs(after[0] - before[0]) < 0.005 and abs(after[1] - before[1]) < 0.005  # follows
    ui.command(page, "Texte").click()
    _click_page(page, 0.6, 0.6)
    # step 21 (recette 21, point 1): a click elsewhere on the page lays a second case, the
    # first keeps its text
    expect(page.locator(BLOCK)).to_have_count(2)
    expect(page.locator(BLOCK).first.get_by_label("Texte à ajouter")).to_have_js_property("value", "Perdu")
    # step 21 (recette 21, point 6): another page asks nothing; the cases wait on page 1,
    # hidden on page 2, and nothing is written
    page.locator('.thumb[data-page="1"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "1")
    expect(page.locator("#input-dialog")).to_be_hidden()
    expect(page.locator(BLOCK)).to_have_count(2)
    expect(page.locator(BLOCK).first).to_be_hidden()
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert all(r.startswith(("http://127.0.0.1", "data:")) for r in page.requests)
