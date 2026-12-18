"""Step 30 from the page: « Détecter les champs » of « Préparer » (recette 30, points 2 and 3).

The page is driven as a user does: the task « Formulaire », « Préparer », the button « Détecter les
champs », a click on a proposal, « Tout créer », Échap, a second click on the button, the zoom
buttons, Ctrl+Z. Each effect is read on the page (the proposals drawn, the panel « Champs détectés »)
and by GET /api/formprep/fields; the PDF are those of tests/fixtures/e30_pdfs.py (EXPECTED lists the
zones of the flat form as shown on screen). Captures go to EDITEUR_PDF_CAPTURES, by default a folder
captures of the temporary folder of the test.
"""

from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import expect

from fixtures import e30_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"
FOUND = '[role=region][aria-label="Champs détectés"]'
PROPOSAL = "#formprep-layer .e30-prop"
NAMES = [name for name, *_ in e30_pdfs.EXPECTED]


def _until(page, expr, arg=None, timeout=10.0):
    """Poll `expr` until true. It may return a promise (Editor.api): page.wait_for_function takes
    a pending promise for a truthy value and returns at once, page.evaluate awaits it."""
    for _ in range(int(timeout * 10)):
        if page.evaluate(expr, arg):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"still false after {timeout} s: {expr}")


def _captures(tmp_path) -> Path:
    folder = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _prepare(page, ui, data, name="fiche.pdf", pages=1):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator(MODE).get_by_role("button", name="Préparer", exact=True)).to_have_attribute("aria-pressed", "true")


def _detect_button(page):
    return page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True)


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _state(page):
    return page.evaluate("({rev: Editor.state.doc.revision, modified: Editor.state.doc.modified,"
                         " undo: Editor.state.doc.undo_label})")


def _shown(page):
    """The proposals drawn: name and rect of the displayed page, in points."""
    return page.evaluate("""() => {
      const img = document.getElementById('page-image');
      const pg = Editor.state.doc.pages[Editor.state.page];
      const s = img.getBoundingClientRect().width / pg.width;
      const o = img.getBoundingClientRect();
      return [...document.querySelectorAll('#formprep-layer .e30-prop')].map((b) => {
        const r = b.getBoundingClientRect();
        return {name: b.dataset.name, kind: b.dataset.kind,
                rect: [(r.left - o.left) / s, (r.top - o.top) / s, (r.right - o.left) / s, (r.bottom - o.top) / s]};
      });
    }""")


def _near(a, b, tol=4.0):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def _settled(page, selector):
    # the layer is redrawn after a zoom, once for the zoom and once for the new image: wait until
    # the element read stays the same for 300 ms
    _until(page, "(sel) => new Promise((done) => { const b = document.querySelector(sel);"
                           " setTimeout(() => done(!!b && b.isConnected && document.querySelector(sel) === b), 300); })",
                           arg=selector)


def _zoom_to(page, target):
    for _ in range(12):
        zoom = page.evaluate("Editor.state.zoom")
        if abs(zoom - target) < 1e-6:
            return
        page.locator("#btn-zoom-in" if zoom < target else "#btn-zoom-out").click()
        page.wait_for_function("(z) => Editor.state.zoom !== z", arg=zoom)
    raise RuntimeError(f"precondition: the zoom {target} is reached by the buttons")


def test_proposals_are_drawn_dashed_apart_from_fields_and_counted_page_by_page(page, ui, tmp_path):
    _prepare(page, ui, e30_pdfs.flat_form())
    before = _state(page)
    _detect_button(page).click()
    expect(page.locator(PROPOSAL)).to_have_count(len(NAMES))
    expect(_detect_button(page)).to_have_attribute("aria-pressed", "true")
    found = page.locator(FOUND)
    expect(found).to_contain_text("9 propositions trouvées")
    expect(found).to_contain_text("Page 1 : 9 propositions")
    shown = _shown(page)
    for name, kind, _multi, rect in e30_pdfs.EXPECTED:
        hit = [p for p in shown if p["name"] == name]
        assert len(hit) == 1 and hit[0]["kind"] == kind and _near(hit[0]["rect"], rect, 8), (name, hit)
    # no two proposals cover each other, none carries a handle
    for i, a in enumerate(shown):
        for b in shown[i + 1:]:
            ra, rb = a["rect"], b["rect"]
            assert min(ra[2], rb[2]) - max(ra[0], rb[0]) <= 0.5 or min(ra[3], rb[3]) - max(ra[1], rb[1]) <= 0.5, (a, b)
    assert page.locator(f"{PROPOSAL} .e29-h").count() == 0
    style = page.locator(PROPOSAL).first.evaluate("b => [getComputedStyle(b).borderTopStyle, getComputedStyle(b).borderTopColor]")
    assert style[0] == "dashed"
    # the detection changes nothing in the document
    assert _state(page) == before
    assert _fields(page) == []
    # a field drawn beside them wears another colour
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()
    width = page.evaluate("Editor.state.doc.pages[0].width")
    img = page.locator("#page-image").bounding_box()
    s = img["width"] / width
    page.mouse.click(img["x"] + 450 * s, img["y"] + 150 * s)  # an empty place of the form, on screen
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    field = page.locator("#formprep-layer .e29-field").first.evaluate("b => getComputedStyle(b).borderTopColor")
    assert field != style[1]
    page.keyboard.press("Escape")  # the field let go, the proposals stay
    expect(page.locator(PROPOSAL)).to_have_count(len(NAMES))
    folder = _captures(tmp_path)
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        page.locator("#viewer").screenshot(path=str(folder / f"e30-propositions-{theme}.png"))
        page.locator("#side").screenshot(path=str(folder / f"e30-detection-panneau-{theme}.png"))


def test_a_click_creates_one_field_named_by_its_label_and_tout_creer_the_rest_in_one_step(page, ui):
    _prepare(page, ui, e30_pdfs.flat_form())
    _detect_button(page).click()
    expect(page.locator(PROPOSAL)).to_have_count(len(NAMES))
    page.get_by_role("button", name="Proposition Date de naissance (texte)", exact=True).click()
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    fields = _fields(page)
    assert fields[0]["name"] == "Date de naissance" and fields[0]["kind"] == "text"
    assert _near(fields[0]["rect"], e30_pdfs.EXPECTED[2][3], 8), fields[0]["rect"]
    expect(page.locator(PROPOSAL)).to_have_count(len(NAMES) - 1)
    expect(page.locator(FOUND)).to_contain_text("8 propositions trouvées")
    one = _state(page)
    assert one["modified"]
    # « Tout créer »: every proposal left of the page, one step
    page.locator(FOUND).get_by_role("button", name="Tout créer", exact=True).click()
    _until(page, "(n) => Editor.api('/api/formprep/fields').then(d => d.fields.length === n)", arg=len(NAMES))
    expect(page.locator(PROPOSAL)).to_have_count(0)
    fields = _fields(page)
    assert sorted(f["name"] for f in fields) == sorted(NAMES), [f["name"] for f in fields]
    by_name = {f["name"]: f for f in fields}
    for name, kind, multi, rect in e30_pdfs.EXPECTED:
        assert by_name[name]["kind"] == kind, name
        if kind == "text":
            assert bool(by_name[name]["props"].get("multiline")) == multi, name
    assert page.evaluate("Editor.state.doc.undo_label") != one["undo"]
    # one step for « Tout créer », one for the click
    page.locator("#btn-undo").click()
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    page.locator("#btn-undo").click()
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 0)")


def test_a_name_taken_gets_a_number(page, ui):
    _prepare(page, ui, e30_pdfs.flat_form())
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()
    width = page.evaluate("Editor.state.doc.pages[0].width")
    img = page.locator("#page-image").bounding_box()
    s = img["width"] / width
    page.mouse.click(img["x"] + 450 * s, img["y"] + 150 * s)  # an empty place of the form, on screen
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    name = page.locator(PROPS).get_by_label("Nom", exact=True)
    name.fill("Nom")
    name.press("Enter")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields[0].name === 'Nom')")
    _detect_button(page).click()
    page.get_by_role("button", name="Proposition Nom (texte)", exact=True).click()
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 2)")
    assert sorted(f["name"] for f in _fields(page)) == ["Nom", "Nom2"]


def test_escape_and_a_second_click_take_the_proposals_away_creating_nothing(page, ui):
    _prepare(page, ui, e30_pdfs.flat_form())
    before = _state(page)
    _detect_button(page).click()
    expect(page.locator(PROPOSAL)).to_have_count(len(NAMES))
    page.keyboard.press("Escape")
    expect(page.locator(PROPOSAL)).to_have_count(0)
    expect(page.locator(FOUND)).to_be_hidden()
    expect(_detect_button(page)).to_have_attribute("aria-pressed", "false")
    _detect_button(page).click()
    expect(page.locator(PROPOSAL)).to_have_count(len(NAMES))
    _detect_button(page).click()
    expect(page.locator(PROPOSAL)).to_have_count(0)
    assert _fields(page) == [] and _state(page) == before


def test_a_scan_and_a_blank_page_say_why_nothing_is_proposed(page, ui):
    _prepare(page, ui, e30_pdfs.mixed_pages(), name="trois.pdf", pages=3)
    _detect_button(page).click()
    found = page.locator(FOUND)
    expect(found).to_contain_text("Page 1 : 9 propositions")
    expect(found).to_contain_text("Page 2 : aucune proposition, la page est un scan")
    expect(found).to_contain_text("« Corriger », « Reconnaissance Textuelle du document (OCR) »")
    expect(found).to_contain_text("Page 3 : aucune proposition, la page n'a ni trait ni texte")
    expect(page.locator(PROPOSAL)).to_have_count(9)
    page.get_by_role("button", name="Page 2", exact=True).click()
    page.wait_for_function("Editor.state.page === 1")
    expect(page.locator(PROPOSAL)).to_have_count(0)
    expect(found.get_by_role("button", name="Tout créer", exact=True)).to_be_disabled()


def test_proposals_of_a_turned_page_follow_the_screen_and_the_zoom(page, ui):
    _prepare(page, ui, e30_pdfs.turned_form())
    if page.evaluate("Editor.state.doc.pages[0].rotation") != 90:
        raise RuntimeError("precondition: the page is turned by 90 degrees")
    _detect_button(page).click()
    expect(page.locator(PROPOSAL)).to_have_count(len(NAMES))
    for zoom in (1, 2):
        _zoom_to(page, zoom)
        _settled(page, PROPOSAL)
        shown = _shown(page)
        for name, _kind, _multi, rect in e30_pdfs.EXPECTED:
            hit = [p for p in shown if p["name"] == name]
            assert len(hit) == 1 and _near(hit[0]["rect"], rect, 8), (zoom, name, hit)
    page.get_by_role("button", name="Proposition Adresse (texte)", exact=True).click()
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    field = _fields(page)[0]
    assert field["name"] == "Adresse" and field["props"]["multiline"]
    # the field lies where the proposal was shown: back to the screen through the turn of the page
    shown = page.evaluate("""(r) => {
      const pg = Editor.state.doc.pages[0];
      return EditorFormPrep.toDisplay(pg, r);
    }""", field["rect"])
    assert _near(shown, e30_pdfs.EXPECTED[4][3], 8), shown
