"""Step 22 from the page (page, server, engine): the blank page, recette points 1 to 7 and 9 to 11.

The button of the bar (first of the bar, « Nouvelle page vierge (Ctrl+N) »), the button of the
empty screen and Ctrl+N open « Sans titre.pdf », one blank A4 portrait page, not modified; every
tool works on it; « Enregistrer » goes to « Enregistrer sous » with that name; it replaces an open
PDF after the usual questions (texts in progress with « Annuler », then the changes not saved),
the original file never written. The real window (WebView2) is in test_e22_fenetre_reelle.py.
"""

from __future__ import annotations

import hashlib
import re

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
from fixtures import e01_pdfs, e02_pdfs as f, e03_pdfs

NAME = "Sans titre.pdf"
LABEL = "Nouvelle page vierge (Ctrl+N)"
DIALOG = "#input-dialog"
BLOCK = ".e03-image"


def bar_button(page):
    return page.get_by_role("toolbar", name="Barre d'outils").get_by_role("button", name=LABEL, exact=True)


def home_button(page):
    return page.locator("#empty-state").get_by_role("button", name="Nouvelle page vierge", exact=True)


def is_blank(page):
    """The blank document is shown: its name, « 1 page », one thumbnail, its page drawn, not modified."""
    expect(page.locator("#doc-name")).to_have_text(NAME)
    expect(page.locator("#doc-pages")).to_have_text("1 page")
    expect(page.locator(".thumb")).to_have_count(1)
    expect(page.locator("#empty-state")).to_be_hidden()
    page.wait_for_function("""() => { const i = document.getElementById('page-image');
        return !i.hidden && i.complete && i.naturalWidth > 0; }""")
    doc = page.evaluate("Editor.state.doc")
    assert doc["name"] == NAME and doc["path"] is None and doc["page_count"] == 1
    assert (doc["pages"][0]["width"], doc["pages"][0]["height"]) == (595, 842)
    assert doc["modified"] is False and not doc["can_undo"] and not doc["can_redo"]
    expect(page.locator("#doc-modified")).to_be_hidden()
    expect(page.locator("#btn-undo")).to_be_disabled()
    expect(page.locator("#btn-redo")).to_be_disabled()
    return doc


def open_path(page, path):
    """Open a file of the disk as the window does (it keeps its own file)."""
    page.evaluate("(p) => Editor._openPath(p)", str(path))
    expect(page.locator("#doc-name")).to_have_text(path.name)


def wait_asked(page, asked, n):
    """Until the n-th native question was asked (the dialog events come in Playwright calls)."""
    for _ in range(50):
        if len(asked["asked"]) >= n:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(300)
    assert len(asked["asked"]) == n, asked["asked"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fill_save_path(page, path):
    dialog = page.get_by_role("dialog", name="Enregistrer sous")
    expect(dialog).to_be_visible()
    page.get_by_label("Chemin du fichier").fill(str(path))
    dialog.get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


BAR_FITS = """() => {
  const bar = document.getElementById('toolbar').getBoundingClientRect();
  const items = [...document.querySelectorAll('#toolbar > *')].filter((e) => e.getClientRects().length);
  const bad = [];
  let right = -Infinity;
  for (const e of items) {
    const r = e.getBoundingClientRect();
    const name = e.id || e.className;
    if (r.left < bar.left - 0.5 || r.right > bar.right + 0.5) bad.push(name + ' out of the bar');
    if (r.left < right - 0.5) bad.push(name + ' overlaps the one before');
    right = r.right;
    if (e.tagName === 'BUTTON' && (e.scrollWidth > e.clientWidth + 1 || r.width < 32)) bad.push(name + ' cut');
  }
  return bad;
}"""


# ---- points 1 to 4: the buttons and Ctrl+N ----------------------------------------------------------

def test_bar_button_first_named_reached_by_tab_and_fits_at_both_widths(page, ui):
    first = page.evaluate("document.querySelector('#toolbar > *').id")
    assert first == "btn-new", f"the first element of the bar is {first}"
    button = bar_button(page)
    expect(button).to_have_attribute("title", LABEL)
    assert page.locator("#btn-new use").get_attribute("href") == "#i-new"
    assert page.locator("#icons #i-new path").count() >= 2
    order = page.evaluate("[...document.querySelectorAll('#toolbar > button')].map((b) => b.id)")
    assert order.index("btn-new") + 1 == order.index("btn-open")
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
        for width, height in ((1024, 720), (1440, 900), (1920, 1080)):
            page.set_viewport_size({"width": width, "height": height})
            expect(button).to_be_visible()
            expect(button).to_be_enabled()
            assert page.evaluate(BAR_FITS) == [], (theme, width)
            # the colour of the icon is that of the other enabled icon buttons of the bar
            colours = page.evaluate("""() => [...document.querySelectorAll('#toolbar .tb.icon:not(:disabled) .ic')]
                .map((i) => getComputedStyle(i).color)""")
            assert len(set(colours)) == 1, (theme, colours)
    # Tab reaches it (Maj+Tab from « Ouvrir »), Entrée opens the blank document
    page.set_viewport_size({"width": 1024, "height": 720})
    page.locator("#btn-open").focus()
    page.keyboard.press("Shift+Tab")
    expect(button).to_be_focused()
    page.keyboard.press("Enter")
    first_blank = is_blank(page)
    # visible and enabled with a document, and Espace replaces it by another blank document
    expect(button).to_be_enabled()
    assert page.evaluate(BAR_FITS) == []
    button.focus()
    page.keyboard.press(" ")
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=first_blank["revision"])
    is_blank(page)
    # with a PDF of the user open, still there and enabled
    ui.open_bytes(page, "autre.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "autre.pdf", 3)
    expect(button).to_be_visible()
    expect(button).to_be_enabled()
    assert page.evaluate(BAR_FITS) == []


def test_home_button_beside_ouvrir_un_pdf_and_the_text_cites_the_blank_page(page):
    empty = page.locator("#empty-state")
    expect(empty).to_be_visible()
    expect(empty).to_contain_text("page vierge")
    opener = empty.get_by_role("button", name="Ouvrir un PDF", exact=True)
    home = home_button(page)
    expect(home).to_be_visible()
    assert page.locator("#btn-new-empty use").get_attribute("href") == "#i-new"
    a, b = opener.bounding_box(), home.bounding_box()
    assert abs((a["y"] + a["height"] / 2) - (b["y"] + b["height"] / 2)) <= 1, (a, b)
    assert 0 <= b["x"] - (a["x"] + a["width"]) <= 24, (a, b)
    assert b["height"] >= 40
    home.click()
    is_blank(page)
    expect(empty).to_be_hidden()
    expect(home).to_be_hidden()


def test_ctrl_n_opens_the_blank_document_without_a_second_window(page):
    popups = []
    page.context.on("page", lambda p: popups.append(p))
    page.evaluate("""() => { window.__prevented = [];
        window.addEventListener('keydown', (e) => { if (e.key.toLowerCase() === 'n') window.__prevented.push(e.defaultPrevented); });
    }""")
    page.locator("#viewer").click(position={"x": 20, "y": 20})
    page.keyboard.press("Control+n")
    is_blank(page)
    page.keyboard.press("Control+n")
    page.wait_for_timeout(500)
    assert page.evaluate("window.__prevented") == [True, True]
    assert popups == [] and len(page.context.pages) == 1


# ---- points 5 and 7: not modified until changed; Enregistrer goes to Enregistrer sous ---------------

def test_not_modified_until_a_change_and_undo_brings_it_back(page, ui):
    asked = C.confirms(page)
    bar_button(page).click()
    is_blank(page)
    T._add(page, ui, "Premier changement", 0.2, 0.2)
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(page.locator("#btn-undo")).to_be_enabled()
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    page.wait_for_function("Editor.state.doc.modified === false")
    expect(page.locator("#doc-modified")).to_be_hidden()
    # unmodified again: replacing it asks nothing
    bar_button(page).click()
    page.wait_for_function("!Editor.state.doc.can_redo")
    is_blank(page)
    assert asked["asked"] == []


def test_enregistrer_asks_a_path_named_sans_titre_then_writes_its_file(page, ui, tmp_path):
    C.confirms(page)
    page.keyboard.press("Control+n")
    is_blank(page)
    T._add(page, ui, "Écrit sur la page vierge", 0.2, 0.2)
    assert list(tmp_path.glob("*.pdf")) == []
    # Ctrl+S: Enregistrer sous, the name proposed; Échap writes nothing
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+s")
    dialog = page.get_by_role("dialog", name="Enregistrer sous")
    expect(dialog).to_be_visible()
    expect(page.get_by_label("Chemin du fichier")).to_have_value(re.compile(r"^\d{4}-\d{2}-\d{2} Écrit sur la page vierge\.pdf$"))
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    assert page.evaluate("Editor.state.doc.path") is None
    # the button: the same window, then the file
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    expect(page.get_by_label("Chemin du fichier")).to_have_value(re.compile(r"^\d{4}-\d{2}-\d{2} Écrit sur la page vierge\.pdf$"))
    out = tmp_path / NAME
    fill_save_path(page, out)
    doc = page.evaluate("Editor.state.doc")
    assert doc["path"] == str(out) and doc["name"] == NAME and doc["modified"] is False
    with pymupdf.open(out) as written:
        assert written.page_count == 1 and tuple(written[0].rect)[2:] == (595, 842)
        assert "Écrit sur la page vierge" in written[0].get_text()
    # Enregistrer again: no question, its own file
    T._add(page, ui, "Second texte", 0.2, 0.5)
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    expect(page.locator(".message.success", has_text="Document enregistré")).to_have_attribute("data-count", "2")
    expect(dialog).to_be_hidden()
    with pymupdf.open(out) as written:
        assert "Second texte" in written[0].get_text()
    # opened again by Ouvrir: one A4 portrait page with what was added
    f.open_doc(page, out.read_bytes(), "relu.pdf")
    reread = page.evaluate("Editor.state.doc")
    assert reread["page_count"] == 1 and (reread["pages"][0]["width"], reread["pages"][0]["height"]) == (595, 842)
    assert sorted(o["settings"]["text"] for o in C.editable(page)) == ["Second texte", "Écrit sur la page vierge"]


# ---- point 6: every tool on the blank document ------------------------------------------------------

def _stroke(page, canvas, points):
    box = canvas.bounding_box()
    xs = [(box["x"] + box["width"] * px, box["y"] + box["height"] * py) for px, py in points]
    page.mouse.move(*xs[0])
    page.mouse.down()
    for x, y in xs[1:]:
        page.mouse.move(x, y, steps=4)
    page.mouse.up()


def _pose(page):
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")


PRINTS = """() => { window.__prints = [];
  window.print = () => { const v = document.getElementById('print-view');
    window.__prints.push(v ? [...v.querySelectorAll('img')].length : -1); }; }"""


def test_every_tool_works_on_the_blank_document(page, ui, tmp_path):
    asked = C.confirms(page)
    home_button(page).click()
    is_blank(page)
    # Imprimer: one sheet
    page.evaluate(PRINTS)
    page.get_by_role("button", name="Imprimer", exact=True).click()
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    page.wait_for_function("window.__prints.length >= 1")
    page.wait_for_timeout(300)
    assert page.evaluate("window.__prints") == [1]
    # Supprimer the only page: refused as anywhere
    ui.open_task(page, "Pages")
    page.get_by_role("button", name="Supprimer", exact=True).click()
    f.wait_message(page, "error", "Un document garde au moins une page")
    assert not page.evaluate("Editor.state.doc.modified")
    # Texte: two cases, applied by « Oui » of Enregistrer sous
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Case une")
    C.lay(page, 0.5, 0.6, "Case deux")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.locator(DIALOG).get_by_role("button", name="Oui", exact=True).click()
    out = tmp_path / "outils.pdf"
    fill_save_path(page, out)
    # the three signatures
    dialog = ui.signature_tab(page, "Dessiner")
    _stroke(page, dialog.get_by_label("Cadre de dessin"), [(0.1, 0.5), (0.4, 0.3), (0.7, 0.6), (0.9, 0.4)])
    dialog.get_by_role("button", name="Poser la signature seule").click()
    _pose(page)
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if fonts:
        dialog = ui.signature_tab(page, "Saisir son nom")
        dialog.get_by_label("Nom", exact=True).fill("Jeanne Vierge")
        dialog.get_by_role("button", name="Poser la signature seule").click()
        _pose(page)
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "sig.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()}])
    _pose(page)
    # Tourner, then Insérer un PDF
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function("Editor.state.doc.pages[0].rotation === 90")
    ui.open_task(page, "Pages")
    f.pick(page, "Insérer un PDF", [("source.pdf", f.source_pdf(), "application/pdf")])
    f.wait_message(page, "success", "2 pages insérées")
    expect(page.locator(".thumb")).to_have_count(3)
    # Enregistrer: its file, without a question
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    expect(page.locator(".message.success", has_text="Document enregistré")).to_have_attribute("data-count", "2")
    with pymupdf.open(out) as written:
        assert written.page_count == 3 and written[0].rotation == 90
        text = written[0].get_text().replace("\xa0", " ")
        assert "Case une" in text and "Case deux" in text
        assert len(written[0].get_images()) >= 2
        if fonts:
            assert "Jeanne Vierge" in text
    # Images vers PDF: replaces the blank document saved, without a question
    ui.open_task(page, "Convertir")
    f.pick(page, "Images vers PDF", [("photo.png", f.png_image(), "image/png")])
    expect(page.locator("#doc-name")).to_have_text("photo.pdf")
    assert asked["asked"] == []


# ---- points 9 to 11: replacing a document, and being replaced ---------------------------------------

def test_replacing_an_open_pdf_after_the_usual_questions(page, ui, tmp_path):
    asked = C.confirms(page)
    source = tmp_path / "origine.pdf"
    source.write_bytes(e03_pdfs.pages_pdf())
    before = digest(source)
    # nothing pending, nothing changed: replaced at the click
    open_path(page, source)
    bar_button(page).click()
    is_blank(page)
    assert asked["asked"] == []
    # a text in progress: asked with Annuler; Annuler keeps everything as it was
    open_path(page, source)
    T._go(page, 1)
    T._add(page, ui, "Déjà validé", 0.2, 0.2)
    C.arm(page, ui)
    area = C.lay(page, 0.4, 0.4, "En attente")
    kept = page.evaluate("[Editor.state.doc.revision, Editor.state.doc.undo_label, Editor.state.page]")
    bar_button(page).click()
    dialog = page.locator(DIALOG)
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("button", name="Annuler", exact=True)).to_be_visible()
    dialog.get_by_role("button", name="Annuler", exact=True).click()
    expect(dialog).to_be_hidden()
    expect(page.locator("#doc-name")).to_have_text("origine.pdf")
    expect(area).to_have_js_property("value", "En attente")
    expect(page.locator(C.CASE)).to_have_count(1)
    assert page.evaluate("[Editor.state.doc.revision, Editor.state.doc.undo_label, Editor.state.page]") == kept
    expect(page.locator("#page-image")).to_have_attribute("data-page", "1")
    assert asked["asked"] == []
    # Ctrl+N, « Non » to the texts, then the changes not saved refused: still the PDF, untouched
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    asked["accept"] = False
    page.keyboard.press("Control+n")
    dialog.get_by_role("button", name="Non", exact=True).click()
    wait_asked(page, asked, 1)
    expect(page.locator("#doc-name")).to_have_text("origine.pdf")
    page.wait_for_timeout(300)
    assert len(asked["asked"]) == 1 and "modifications non enregistrées" in asked["asked"][0]
    assert page.evaluate("[Editor.state.doc.revision, Editor.state.doc.undo_label, Editor.state.page]") == kept
    expect(page.locator(".thumb")).to_have_count(3)
    # accepted: replaced by the blank document
    asked["accept"] = True
    bar_button(page).click()
    is_blank(page)
    assert len(asked["asked"]) == 2
    assert digest(source) == before


@pytest.mark.parametrize("kind", ["protege", "signe"])
def test_a_protected_or_signed_pdf_is_replaced_and_leaves_nothing(page, ui, tmp_path, kind):
    if kind == "protege":
        ui.open_bytes(page, "protege.pdf", e01_pdfs.encrypted_pdf())
        page.get_by_label("Mot de passe", exact=True).fill(e01_pdfs.PASSWORD)
        page.get_by_role("button", name="Ouvrir le document").click()
        ui.wait_open(page, "protege.pdf", 1)
        assert page.evaluate("Editor.state.doc.encrypted")
    else:
        ui.open_bytes(page, "signe.pdf", e01_pdfs.signed_pdf())
        ui.wait_open(page, "signe.pdf", 1)
        expect(page.locator("#signature-warning")).to_be_visible()
    page.keyboard.press("Control+n")
    doc = is_blank(page)
    expect(page.locator("#signature-warning")).to_be_hidden()
    assert doc["encrypted"] is False and doc["signed"] is False and doc["unknown_owner"] is False
    T._add(page, ui, "Sans protection", 0.2, 0.2)
    out = tmp_path / "vierge.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    fill_save_path(page, out)
    with pymupdf.open(out) as written:
        assert not written.needs_pass and not (written.metadata or {}).get("encryption")
        assert written.permissions == pymupdf.open(stream=e01_pdfs.simple_pdf(), filetype="pdf").permissions


def test_opening_over_a_modified_blank_asks_and_any_new_document_starts_at_page_1(page, ui):
    asked = C.confirms(page)
    # a long document scrolled down, then replaced: page 1 at the top, history empty
    ui.open_bytes(page, "long.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "long.pdf", 3)
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function("Editor.state.doc.can_undo")
    T._go(page, 2)
    page.locator("#viewer").evaluate("(v) => { v.scrollTop = v.scrollHeight; }")
    page.wait_for_function("document.getElementById('viewer').scrollTop > 0")
    bar_button(page).click()
    is_blank(page)
    assert len(asked["asked"]) == 1
    assert page.evaluate("[Editor.state.page, document.getElementById('viewer').scrollTop]") == [0, 0]
    # the blank document changed: Ouvrir asks, refused keeps it
    T._add(page, ui, "Ne pas perdre", 0.2, 0.2)
    asked["accept"] = False
    ui.open_bytes(page, "autre.pdf", e01_pdfs.multi_page_pdf())
    wait_asked(page, asked, 2)
    assert len(asked["asked"]) == 2 and "modifications non enregistrées" in asked["asked"][1]
    expect(page.locator("#doc-name")).to_have_text(NAME)
    assert page.evaluate("Editor.state.doc.modified")
    # with a text in progress on it: asked first, with Annuler
    C.arm(page, ui)
    C.lay(page, 0.5, 0.5, "En cours")
    ui.open_bytes(page, "autre.pdf", e01_pdfs.multi_page_pdf())
    expect(page.locator(DIALOG).get_by_role("button", name="Annuler", exact=True)).to_be_visible()
    page.locator(DIALOG).get_by_role("button", name="Annuler", exact=True).click()
    expect(page.locator("#doc-name")).to_have_text(NAME)
    assert len(asked["asked"]) == 2
    # accepted: the other document opens, page 1 at the top, no history
    asked["accept"] = True
    ui.open_bytes(page, "autre.pdf", e01_pdfs.multi_page_pdf())
    page.locator(DIALOG).get_by_role("button", name="Non", exact=True).click()
    ui.wait_open(page, "autre.pdf", 3)
    assert len(asked["asked"]) == 3
    assert page.evaluate("[Editor.state.page, document.getElementById('viewer').scrollTop, Editor.state.doc.can_undo]") \
        == [0, 0, False]
