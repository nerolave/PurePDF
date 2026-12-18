"""Step 36, recette points 7 and 8: every tool acts on the page clicked, the page on the right of a
row above all.

A wide browser window (1 920 x 1 080), four A4 pages, « Deux pages côte à côte » pressed: pages 1
and 2 side by side. Each test uses a tool on page 2, the page on the right, by a click or a drag on
its place in the row (never through its thumbnail first), then reads what the PDF received, by
the route the page itself reads or by « Enregistrer sous » and pymupdf, and checks that page 1
received nothing. Point 8: a case of text, a field of the form and a field being prepared stay on
their page at the zoom, at the scroll and when the rows are made again (a window resized, the
panel closed). No clipboard of the system: the menu of « Sélectionner » is opened, its copy is
not played.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, ocr
from fixtures import e05_pdfs
from fixtures import e08_formulaires_pdfs as f8
from fixtures import e33_pdfs as f33
from test_e03_texte import BLOCK, FORMAT, _save_as
from test_e05_corriger import displayed
from test_e08_signature import _draw
from test_e36_deux_pages import ORDINARY, WIDE, current, open_doc, set_panel, settle, side_by_side, two_pages

NAME = "outils36.pdf"
BOX = (300, 300, 314, 314)          # a square drawn on every page, for « Cocher »
FIELD = (72, 420, 272, 442)         # a text field on every page, « champN »


def tools_pdf() -> bytes:
    doc = pymupdf.open()
    for n in range(4):
        p = doc.new_page(width=595, height=842)
        p.insert_text((72, 100), f"Bonjour page{n + 1}", fontname="helv", fontsize=14)
        p.insert_text((72, 140), f"Ligne alpha numero{n + 1}", fontname="helv", fontsize=14)
        p.draw_rect(pymupdf.Rect(BOX), color=(0, 0, 0), width=1)
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = f"champ{n + 1}"
        w.rect = pymupdf.Rect(FIELD)
        w.field_value = ""
        p.add_widget(w)
    data = doc.tobytes()
    doc.close()
    return data


def word_rect(n: int, word: str) -> pymupdf.Rect:
    doc = pymupdf.open("pdf", tools_pdf())
    found = doc[n].search_for(word)
    doc.close()
    assert found, word
    return found[0]


def at(page, n: int, x: float, y: float) -> tuple[float, float]:
    """The screen point of the point (x, y) of page n (0 based), on its place in the row."""
    box = page.locator(f'.page-slot[data-page="{n}"]').bounding_box()
    width = page.evaluate("(n) => Editor.state.doc.pages[n].width", n)
    s = box["width"] / width
    return box["x"] + x * s, box["y"] + y * s


def on_page(page, locator, n: int) -> tuple[float, float]:
    """The top left corner of `locator` in points of page n; asserts it lies inside that page."""
    for _ in range(30):
        box = locator.bounding_box()
        if box:
            break
        page.wait_for_timeout(100)
    slot = page.locator(f'.page-slot[data-page="{n}"]').bounding_box()
    width = page.evaluate("(n) => Editor.state.doc.pages[n].width", n)
    s = slot["width"] / width
    assert slot["x"] - 1 <= box["x"] and box["x"] + box["width"] <= slot["x"] + slot["width"] + 1, (box, slot)
    assert slot["y"] - 1 <= box["y"] and box["y"] + box["height"] <= slot["y"] + slot["height"] + 1, (box, slot)
    return (box["x"] - slot["x"]) / s, (box["y"] - slot["y"]) / s


def stays(page, locator, n: int, where: tuple[float, float], what: str) -> None:
    """`locator` keeps its place on page n (2 points at most), once the layers are placed again."""
    got = None
    for _ in range(20):
        got = on_page(page, locator, n)
        if abs(got[0] - where[0]) <= 2 and abs(got[1] - where[1]) <= 2:
            return
        page.wait_for_timeout(100)
    raise AssertionError((what, got, where))


def setup(page, ui) -> None:
    open_doc(page, ui, tools_pdf(), NAME, 4)
    two_pages(page)
    assert side_by_side(page, 0, 1)
    page.wait_for_function("""() => { const i = document.querySelector('.page-slot[data-page="1"] > img');
                                      return i && i.complete && i.naturalWidth > 0; }""")


def click_right_page(page, x: float = 450, y: float = 700) -> None:
    """A click on a blank point of page 2: it becomes the current page, its selection."""
    page.mouse.click(*at(page, 1, x, y))
    page.wait_for_function("Editor.state.page === 1")


def drawings(page, n: int) -> int:
    return page.evaluate("(n) => Editor.api('/api/cocher/drawings/' + n).then((r) => r.drawings.length)", n)


def revision(page) -> int:
    return page.evaluate("Editor.state.doc.revision")


# ---- point 7: each tool on the page on the right ---------------------------------------------

def test_texte_writes_on_the_page_on_the_right(page, ui, tmp_path):
    setup(page, ui)
    ui.command(page, "Texte").click()
    page.mouse.click(*at(page, 1, 300, 520))
    expect(page.locator(BLOCK)).to_be_visible()
    assert current(page) == 1
    on_page(page, page.get_by_label("Texte à ajouter"), 1)
    page.get_by_label("Texte à ajouter").fill("Bonsoir36")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    target = tmp_path / "texte.pdf"
    _save_as(page, target)
    doc = pymupdf.open(target)
    assert "Bonsoir36" in doc[1].get_text() and "Bonsoir36" not in doc[0].get_text()
    corner = doc[1].search_for("Bonsoir36")[0]
    assert abs(corner.x0 - 300) <= 12 and abs(corner.y0 - 520) <= 20, corner


def test_signature_is_posed_on_the_page_on_the_right(page, ui, tmp_path):
    setup(page, ui)
    click_right_page(page)
    _draw(page, "#c81e1e", ui=ui)
    block = page.locator(".e03-image")
    on_page(page, page.get_by_alt_text("Signature à poser"), 1)
    block.get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    target = tmp_path / "signature.pdf"
    _save_as(page, target)
    doc = pymupdf.open(target)
    origin = pymupdf.open("pdf", tools_pdf())

    def marks(p):
        return len(p.get_images()) + len(p.get_drawings())

    assert marks(doc[1]) > marks(origin[1])
    assert marks(doc[0]) == marks(origin[0])


def test_cocher_marks_the_box_of_the_page_on_the_right(page, ui):
    setup(page, ui)
    before = [drawings(page, 0), drawings(page, 1)]
    ui.command(page, "Cocher").click()
    expect(page.get_by_role("group", name="Outil Cocher")).to_be_visible()
    page.mouse.click(*at(page, 1, BOX[2] + 3, (BOX[1] + BOX[3]) / 2))
    expect(page.locator("#messages")).to_contain_text("Carré trouvé")
    expect(page.locator(".e08c-mark")).to_have_count(1)
    assert current(page) == 1
    on_page(page, page.locator(".e08c-mark"), 1)
    rev = revision(page)
    page.get_by_role("button", name="Écrire les marques").click()
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=rev)
    assert drawings(page, 1) > before[1]
    assert drawings(page, 0) == before[0]


def test_corriger_le_texte_replaces_a_word_of_the_page_on_the_right(page, ui):
    setup(page, ui)
    tool = ui.command(page, "Corriger le texte")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    r = word_rect(1, "Bonjour")
    page.mouse.click(*at(page, 1, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))
    field = page.get_by_label("Nouveau texte")
    field.fill("Salut")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    point = [(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]
    texts = page.evaluate("""async (pt) => {
        const out = [];
        for (const n of [0, 1]) {
          const r = await Editor.api('/api/textedit/locate', {json: {page: n, points: [pt]}, quiet: true}).catch(() => null);
          out.push(r ? r.text : null);
        }
        return out; }""", point)
    assert texts == ["Bonjour", "Salut"], texts


def test_modifier_la_ligne_changes_a_line_of_the_page_on_the_right(page, ui):
    setup(page, ui)
    tool = ui.command(page, "Modifier la ligne")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    r = word_rect(1, "alpha")
    page.mouse.click(*at(page, 1, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    assert "numero2" in zone.inner_text()
    on_page(page, zone, 1)
    zone.click()
    page.keyboard.press("Control+a")
    page.keyboard.type("Ligne changee")
    page.get_by_role("toolbar", name="Mise en forme du texte").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Ligne modifiée.")

    def lines(n):
        a = page.evaluate("(n) => Editor.api('/api/richtext/analyze', {json: {page: n}})", n)
        return [ln["text"] for b in a["blocks"] for ln in b["lines"]]

    assert "Ligne changee" in lines(1)
    assert "Ligne changee" not in lines(0) and "Ligne alpha numero1" in lines(0)


# ---- point 7, the section « PDF scanné » of « Corriger »: the scan of two pages of step 05 ---------

SCAN = "scan36.pdf"


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    """A page whose server reads with the languages of step 05; skipped without them (as step 33)."""
    found = e05_pdfs.tessdata_dir()
    if found is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(found))
    return make_page(server)


@pytest.fixture(scope="module")
def recognised_scan() -> bytes:
    """The scan of two pages of step 05 after the OCR, run once (as test_e20_b07_10)."""
    found = e05_pdfs.tessdata_dir()
    if found is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(ocr.ENV, str(found))
        document.close()
        document.open_bytes(e05_pdfs.two_pages_pdf(), name=SCAN)
        ocr.recognise()
        with document.locked() as doc:
            data = doc.tobytes()
        document.close()
    return data


def scan_setup(page, ui, data: bytes) -> None:
    open_doc(page, ui, data, SCAN, 2)
    two_pages(page)
    assert side_by_side(page, 0, 1)
    page.wait_for_function("""() => { const i = document.querySelector('.page-slot[data-page="1"] > img');
                                      return i && i.complete && i.naturalWidth > 0; }""")


def page_state(n: int) -> tuple[list, bytes]:
    """The words of page n as the server holds it, and the pixels of its rendering."""
    with document.locked() as doc:
        return doc[n].get_text().split(), doc[n].get_pixmap(dpi=50).samples


def test_corriger_le_scan_replaces_a_word_of_the_page_on_the_right(scan_page, ui, recognised_scan):
    page = scan_page
    scan_setup(page, ui, recognised_scan)
    left = page_state(0)
    assert "Annexe" in page_state(1)[0] and "Contrat" in left[0]   # precondition: both pages read
    tool = ui.command(page, "Corriger le scan")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    r, _width = displayed(recognised_scan, "Annexe", 1)
    page.mouse.click(*at(page, 1, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))
    field = page.get_by_label("Texte corrigé")
    expect(field).to_have_value("Annexe")
    assert current(page) == 1
    field.fill("Rapport")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Mot du scan corrigé.")
    right = page_state(1)[0]
    assert "Rapport" in right and "Annexe" not in right, right
    assert page_state(0) == left            # page 1 received nothing, neither its words nor its image


def test_reconnaitre_reads_the_page_clicked_on_the_right(scan_page, ui):
    """The reading of one page (ocr.js, recognise([page]), step 35): « Corriger le texte » clicked
    on a word of page 2 of a scan never read, « Corriger le scan » chosen in the question. The
    button « Reconnaissance Textuelle du document (OCR) » reads every scanned page, so its page is not at stake."""
    page = scan_page
    data = e05_pdfs.two_pages_pdf()
    scan_setup(page, ui, data)
    assert page_state(0)[0] == [] and page_state(1)[0] == []   # precondition: nothing read yet
    ui.command(page, "Corriger le texte").click()
    page.mouse.click(*at(page, 1, 55, 84))   # « Annexe », the second line of page 2 (x 24, base 90)
    ask = page.locator("#scanedit-propose")
    expect(ask).to_be_visible(timeout=15000)
    ask.locator("#scanedit-propose-fix").click()
    expect(page.locator(".message.success").last).to_have_text("1 page reconnue (2).", timeout=60000)
    expect(page.get_by_label("Texte corrigé")).to_have_value("Annexe")
    words = page.evaluate("Editor.api('/api/ocr/locate', {json: {page: 1, point: [55, 84]}, quiet: true})")
    assert words["text"] == "Annexe", words
    assert "Annexe" in page_state(1)[0]
    assert page_state(0)[0] == []            # page 1 was not read


def test_selectionner_selects_the_words_of_the_page_on_the_right_and_opens_its_menu(page, ui, server):
    f33.grant_clipboard(page, server)
    setup(page, ui)
    f33.wait_layer(page, 1)
    words = f33.words(page, 1)
    first = words.filter(has_text="Bonjour").first
    last = words.filter(has_text="page2").first
    f33.drag_select(page, first, last)
    # the words of the layer are laid apart without a space between them in the DOM
    assert "".join(page.evaluate("getSelection().toString()").split()) == "Bonjourpage2"
    r = word_rect(1, "page2")
    f33.right_click(page, 1, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
    assert "Copier" in f33.menu_items(page)
    on_page(page, f33.menu(page), 1)
    page.keyboard.press("Escape")


def test_remplir_fills_the_field_of_the_page_on_the_right(page, ui):
    setup(page, ui)
    click_right_page(page)
    page.wait_for_function("document.querySelector('#form-layer [data-key^=\"1:\"]')")
    control = page.locator("#form-layer").get_by_label("champ2", exact=True)
    where = on_page(page, control, 1)
    assert abs(where[0] - FIELD[0]) <= 2 and abs(where[1] - FIELD[1]) <= 2, where
    control.click()
    page.keyboard.type("Valeur36")
    page.keyboard.press("Tab")
    f8.wait_fields(page, "(fs) => fs.some((x) => x.name === 'champ2' && x.value === 'Valeur36')")
    fields = f8.wait_fields(page, "(fs) => fs.length > 0")
    assert next(x for x in fields if x["name"] == "champ1")["value"] in ("", None)


def test_preparer_creates_the_field_on_the_page_on_the_right(page, ui):
    setup(page, ui)
    ui.open_task(page, "Formulaire")
    mode = page.locator('[role=group][aria-label="Partie du formulaire"]')
    mode.get_by_role("button", name="Préparer", exact=True).click()
    before = len(page.evaluate("Editor.api('/api/formprep/fields')")["fields"])
    page.locator('[role=toolbar][aria-label="Types de champ"]').get_by_role("button", name="Texte", exact=True).click()
    page.mouse.click(*at(page, 1, 300, 600))
    page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then((d) => d.fields.length === n)",
                           arg=before + 1)
    made = [x for x in page.evaluate("Editor.api('/api/formprep/fields')")["fields"] if x["name"] == "Texte1"]
    assert len(made) == 1 and made[0]["page"] == 1, made
    rect = made[0]["rect"]
    assert abs(rect[0] - 300) <= 10 and abs(rect[1] - 600) <= 25, rect


def test_an_operation_of_pages_turns_the_page_clicked_on_the_right(page, ui):
    setup(page, ui)
    click_right_page(page)
    assert page.evaluate("Editor.state.selection") == [1]
    ui.click_command(page, "Tourner à gauche")
    page.wait_for_function("Editor.state.doc.pages[1].rotation === 270")
    assert [p["rotation"] for p in page.evaluate("Editor.state.doc.pages")] == [0, 270, 0, 0]


# ---- point 8: the layers stay on their page ----------------------------------------------------

def test_a_case_of_text_stays_on_its_page_at_the_zoom_the_scroll_and_new_rows(page, ui):
    setup(page, ui)
    ui.command(page, "Texte").click()
    page.mouse.click(*at(page, 1, 300, 520))
    area = page.get_by_label("Texte à ajouter")
    expect(area).to_be_visible()
    area.fill("Reste36")
    where = on_page(page, area, 1)
    page.set_viewport_size(ORDINARY)           # the rows are made again: page 2 under page 1
    settle(page)
    assert not side_by_side(page, 0, 1)
    stays(page, area, 1, where, "window narrowed")
    page.set_viewport_size(WIDE)
    settle(page)
    assert side_by_side(page, 0, 1)
    stays(page, area, 1, where, "window widened")
    page.evaluate("document.getElementById('viewer').scrollTop += 60")
    settle(page)
    stays(page, area, 1, where, "scrolled")
    page.get_by_role("button", name="Zoom arrière").click()
    settle(page)
    stays(page, area, 1, where, "zoomed out")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")


def test_a_field_and_a_prepared_field_stay_on_their_page_when_the_rows_change(page, ui):
    setup(page, ui)
    click_right_page(page)
    page.wait_for_function("document.querySelector('#form-layer [data-key^=\"1:\"]')")
    control = page.locator("#form-layer").get_by_label("champ2", exact=True)
    where = on_page(page, control, 1)
    set_panel(page, False)
    stays(page, control, 1, where, "panel closed")
    page.set_viewport_size(ORDINARY)
    settle(page)
    assert not side_by_side(page, 0, 1)
    stays(page, control, 1, where, "window narrowed")
    page.set_viewport_size(WIDE)
    set_panel(page, True)
    page.get_by_role("button", name="Zoom arrière").click()
    settle(page)
    stays(page, control, 1, where, "zoomed out")
    # a field being prepared, its box on page 2
    ui.open_task(page, "Formulaire")
    page.locator('[role=group][aria-label="Partie du formulaire"]').get_by_role("button", name="Préparer", exact=True).click()
    box = page.locator('#formprep-layer .e29-field[data-name="champ2"]')
    expect(box).to_be_visible()
    where = on_page(page, box, 1)
    page.set_viewport_size(ORDINARY)
    settle(page)
    stays(page, box, 1, where, "window narrowed, Préparer")
    page.set_viewport_size(WIDE)
    settle(page)
    stays(page, box, 1, where, "window widened, Préparer")
