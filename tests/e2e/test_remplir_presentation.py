"""Step 99-remplir: « Remplir » (E) in the presentation. The fields, the boxes only drawn and a text on
the page, by the mouse, the keyboard and the finger; what Échap, Ctrl+Z and « Garder les annotations ? »
do of it; what the file forbids."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e71_glisser_au_doigt import finger_page, slide, tap  # noqa: F401
from test_e81_presentation import _enter
from test_e89_barre_presentation import OFF, ON, bar, in_the_window, key
from fixtures import e08_cocher_pdfs, e08_formulaires_pdfs
from fixtures.e88_pdfs import lesson_pdf

FILLING = "() => document.getElementById('stage').classList.contains('e89-fill-on')"
READING = "() => !document.getElementById('stage').classList.contains('e89-fill-on')"
# the place on the screen of a point of the displayed page
SPOT = """([n, x, y]) => { const r = document.querySelectorAll('#page-column > .page-slot')[n].getBoundingClientRect();
  return [r.left + x * Editor.state.zoom, r.top + y * Editor.state.zoom]; }"""
ACTIVE = "() => { const f = document.activeElement.e08Field; return f ? f.name : null; }"


def start(page, ui, data: bytes, pages: int = 1, fill: bool = True) -> None:
    in_the_window(page)
    ui.open_bytes(page, "a-remplir.pdf", data)
    ui.wait_open(page, "a-remplir.pdf", pages)
    _enter(page)
    if fill:
        page.keyboard.press("e")
        page.wait_for_function(FILLING)


def spot(page, x, y, n=0):
    return page.evaluate(SPOT, [n, x, y])


def aim(page, x, y, n=0):
    """The place on the screen of a point brought into sight, as a user scrolls to it."""
    page.evaluate("([n, x, y]) => Editor.presentation.reveal(n, [x, y - 10, x + 1, y + 10])", [n, x, y])
    page.wait_for_timeout(120)
    return spot(page, x, y, n)


def click(page, x, y, n=0) -> None:
    page.mouse.click(*aim(page, x, y, n))


def values(page) -> dict:
    fields = page.evaluate("Editor.api('/api/overlay/fields')")["fields"]
    return {(f["name"], f.get("on_state") if f["kind"] == "radio" else None): f["value"] for f in fields}


def texts(page, n=0) -> list:
    return page.evaluate("(n) => Editor.api('/api/textlayer/list', {json: {page: n}})", n)["objects"]


def ticks(page, n=0) -> list:
    got = page.evaluate("(n) => Editor.api('/api/cocher/drawings/' + n)", n)
    boxes = [s["center"] for s in got["shapes"]]
    return [d["center"] for d in got["drawings"] if not d["kind"] and min(
        abs(b[0] - d["center"][0]) + abs(b[1] - d["center"][1]) for b in boxes) < 3]


def until(page, read, wanted, what: str) -> None:
    got = None
    for _ in range(60):
        got = read(page)
        if got == wanted:
            return
        page.wait_for_timeout(80)
    raise AssertionError(f"{what}: {got!r} instead of {wanted!r}")


def control(page, name: str):
    return page.locator(f'#form-layer .e08f-field[aria-label^="{name}"]').first


def area(page):
    return page.locator(".remplir-text")


def undo_count(page) -> int:
    return page.evaluate("() => Editor.api('/api/document/info').then((i) => i.can_undo ? 1 : 0)")


# ---- 1. off at each entry ------------------------------------------------------------------------

def test_without_the_button_nothing_can_be_filled(page, ui):
    start(page, ui, e08_formulaires_pdfs.kinds_pdf(), fill=False)
    button = bar(page).get_by_role("button", name="Modifier")
    expect(button).to_have_attribute("aria-pressed", "false")
    box = control(page, "nom").bounding_box()
    page.mouse.click(box["x"] + 20, box["y"] + 5)
    page.keyboard.type("bonjour")
    click(page, 58, 168)
    assert values(page)[("nom", None)] == "" and values(page)[("accord", None)] is False
    key(page, "p")   # the « r » of the word typed took the tool that strikes out
    button.click()
    page.wait_for_function(FILLING)
    expect(button).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    page.wait_for_function(OFF)
    _enter(page)
    expect(button).to_have_attribute("aria-pressed", "false")


# ---- 2. the fields -------------------------------------------------------------------------------

def test_every_kind_of_field_is_filled_by_the_mouse(page, ui):
    start(page, ui, e08_formulaires_pdfs.kinds_pdf())
    page.wait_for_timeout(100)
    control(page, "nom").click()
    # the letters and the digits that command the presentation are letters here
    page.keyboard.type("Vic 12 se L0")
    control(page, "remarque").click()
    page.keyboard.type("un")
    page.keyboard.press("Enter")
    page.keyboard.type("deux")
    control(page, "accord").click()
    until(page, lambda p: values(p)[("accord", None)], True, "the box")
    page.locator('#form-layer input[type="radio"]').nth(1).click()
    page.locator('#form-layer select[aria-label="ville"]').select_option(index=1)
    until(page, lambda p: values(p)[("nom", None)], "Vic 12 se L0", "the text")
    until(page, lambda p: values(p)[("remarque", None)].replace("\r", "\n"), "un\ndeux", "the lines")
    until(page, lambda p: [v for (name, _), v in values(p).items() if name == "Nature"], [False, True, False], "the group")
    assert page.evaluate(ON) and page.evaluate("Editor.presentation.perRow()") == 1


def test_tab_goes_through_the_fields_then_to_the_bar(page, ui):
    start(page, ui, e08_formulaires_pdfs.kinds_pdf())
    seen = []
    for _ in range(9):
        key(page, "Tab")
        name = page.evaluate(ACTIVE)
        if not name:
            break
        seen.append(name)
        if name == "nom":
            page.keyboard.type("Camille")
        if name == "accord":
            page.keyboard.press("Space")
    assert seen == ["nom", "remarque", "accord", "optin", "Nature", "ville", "ville_libre", "couleurs"]
    assert page.evaluate("document.activeElement.closest('#e89-bar') !== null"), "past the last field, the bar"
    until(page, lambda p: (values(p)[("nom", None)], values(p)[("accord", None)]), ("Camille", True), "typed on the way")
    page.keyboard.press("Escape")


def test_tab_goes_from_page_to_page_and_back(page, ui):
    start(page, ui, e08_formulaires_pdfs.rotated_pdf(), pages=2)
    names = []
    for _ in range(4):
        page.keyboard.press("Tab")
        page.wait_for_function("(old) => { const f = document.activeElement.e08Field; return f && f.page + f.name !== old; }",
                               arg=names[-1] if names else "")
        names.append(page.evaluate("() => { const f = document.activeElement.e08Field; return f.page + f.name; }"))
    assert [n[0] for n in names] == ["0", "0", "1", "1"]
    place = page.evaluate("() => { const r = document.activeElement.getBoundingClientRect(); return [r.top, r.bottom, innerHeight]; }")
    assert place[0] >= 0 and place[1] <= place[2] - 60, "in sight, above the bar"
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Shift+Tab")
    page.wait_for_function("(name) => { const f = document.activeElement.e08Field; return f && f.page + f.name === name; }",
                           arg=names[1])


def test_a_box_clicked_leaves_the_arrows_to_the_pages(page, ui):
    start(page, ui, e08_formulaires_pdfs.rotated_pdf(), pages=2)
    page.locator('#form-layer input[type="checkbox"]').first.click()
    page.wait_for_timeout(200)
    key(page, "ArrowRight")
    page.wait_for_function("() => Editor.presentation.page() === 1")


@pytest.mark.parametrize("rows", ["1", "2"])
@pytest.mark.parametrize("smaller", [0, 4])
def test_the_fields_follow_the_page_when_the_margins_open(page, ui, rows, smaller):
    start(page, ui, e08_formulaires_pdfs.rotated_pdf(), pages=2, fill=False)
    page.evaluate("""() => Editor.api('/api/annoter/comment', {json: {text: 'Une note', point: {page: 0, x: 400, y: 400},
      author: 'Nora', revision: Editor.state.doc.revision}}).then(() => Editor.refresh())""")
    key(page, rows)
    for _ in range(smaller):   # a page smaller than the screen: the margins open without a new zoom
        key(page, "-")
    first = page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields.find((f) => f.page === 0 && f.kind === 'text').rect")
    for _ in range(3):
        page.wait_for_timeout(400)
        box, at = page.locator("#form-layer .e08f-field").first.bounding_box(), spot(page, first[0], first[1])
        assert abs(box["x"] - at[0]) < 2 and abs(box["y"] - at[1]) < 2, (box, at)
        key(page, "v")


def test_the_signature_and_the_button_say_why_they_do_nothing(page, ui):
    start(page, ui, e08_formulaires_pdfs.signature_pdf())
    click(page, 150, 150)
    expect(page.locator("#e81-hint")).to_contain_text("Signez dans l'éditeur")
    assert page.evaluate(ON)


# ---- 2. the boxes only drawn, the text -----------------------------------------------------------

@pytest.mark.parametrize("rotation", [0, 90])
def test_a_box_only_drawn_is_ticked_once(page, ui, rotation):
    start(page, ui, e08_cocher_pdfs.form_pdf(rotation), pages=3)
    key(page, "ArrowRight")
    page.wait_for_function("() => Editor.presentation.page() === 1")
    # the square of the middle, (260, 200) of the page before its rotation, clicked near its edge
    x, y = (264, 203) if not rotation else (e08_cocher_pdfs.HEIGHT - 203, 264)
    click(page, x, y, 1)
    until(page, lambda p: [[round(v) for v in c] for c in ticks(p, 1)], [[260, 200]], "the tick")
    expect(page.locator("#e81-hint")).to_contain_text("Case cochée")
    page.wait_for_timeout(200)
    click(page, x, y, 1)
    expect(page.locator("#e81-hint")).to_have_text("Case déjà cochée")
    assert len(ticks(page, 1)) == 1 and not area(page).count()


def test_a_click_beside_a_box_writes_a_text_and_ticks_nothing(page, ui):
    start(page, ui, e08_cocher_pdfs.form_pdf(), pages=3)
    before = len(ticks(page))
    x, y = e08_cocher_pdfs.BOXES[0][0][1]
    click(page, x, y + e08_cocher_pdfs.BOXES[0][0][2] / 2 + 9)
    expect(area(page)).to_be_focused()
    page.keyboard.press("Escape")
    expect(area(page)).to_have_count(0)
    assert len(ticks(page)) == before and not texts(page), "nothing typed, nothing written"


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_a_text_is_written_where_it_was_typed(page, ui, rotation):
    start(page, ui, lesson_pdf(1, rotation))
    click(page, 200, 240)
    # Playwright sends « é » without a key: typed before the field is open, it goes nowhere
    expect(area(page)).to_be_focused()
    page.keyboard.type("Vu par Zo\u00e9 1234 se")
    typed = area(page).bounding_box()
    page.keyboard.press("Escape")
    expect(area(page)).to_have_count(0)
    until(page, lambda p: [t["settings"]["text"] for t in texts(p)], ["Vu par Zo\u00e9 1234 se"], "the text")
    found = page.evaluate("""() => { const p = Editor.state.doc.pages[0], [a, b, c, d, e, f] = p.derotation;
      return Editor.api('/api/textlayer/list', {json: {page: 0}}).then((r) => { const q = r.objects[0].rect, det = a * d - b * c;
        const at = (x, y) => [(d * (x - e) - c * (y - f)) / det, (a * (y - f) - b * (x - e)) / det];
        const [u, v] = [at(q[0], q[1]), at(q[2], q[3])];
        return [Math.min(u[0], v[0]), Math.min(u[1], v[1]), Math.max(u[0], v[0]), Math.max(u[1], v[1])]; }); }""")
    z = page.evaluate("Editor.state.zoom")
    left, top = spot(page, found[0], found[1])
    assert abs(left - typed["x"]) < 4 and abs(top - typed["y"]) < 6 * z, (found, typed)
    assert found[1] < 240 < found[3], "the line lies across the point clicked"


def test_a_text_is_opened_again_changed_then_emptied(page, ui):
    start(page, ui, lesson_pdf())
    click(page, 100, 240)
    page.keyboard.type("Premier")
    page.keyboard.press("Enter")
    page.keyboard.type("jet")
    click(page, 300, 280)   # a click elsewhere writes it, and opens another one
    expect(area(page)).to_have_value("")
    until(page, lambda p: [t["settings"]["text"] for t in texts(p)], ["Premier\njet"], "the lines")
    page.keyboard.press("Escape")
    click(page, 110, 242)
    expect(area(page)).to_have_value("Premier\njet")
    page.keyboard.type("Second")   # taken whole, as a field by Tab
    page.keyboard.press("Control+Enter")
    until(page, lambda p: [t["settings"]["text"] for t in texts(p)], ["Second"], "the change")
    click(page, 110, 242)
    expect(area(page)).to_have_value("Second")
    page.keyboard.press("Delete")
    page.keyboard.press("Escape")
    until(page, lambda p: len(texts(p)), 0, "emptied")


def test_a_text_the_page_cannot_hold_stays_open(page, ui):
    start(page, ui, lesson_pdf())
    click(page, 380, 240)
    page.keyboard.type("Un texte bien trop long pour la place qui reste")
    page.keyboard.press("Escape")
    expect(page.locator("#e81-hint")).to_contain_text("sort de la page")
    expect(area(page)).to_be_focused()
    page.keyboard.press("Control+a")
    page.keyboard.type("Vu")
    page.keyboard.press("Escape")
    until(page, lambda p: [t["settings"]["text"] for t in texts(p)], ["Vu"], "the shorter text")


# ---- 3 and 5. the keys, the typing in progress ----------------------------------------------------

def test_escape_leaves_the_typing_then_filling_then_the_presentation(page, ui):
    start(page, ui, e08_formulaires_pdfs.kinds_pdf())
    control(page, "nom").click()
    page.keyboard.type("Garde")
    page.keyboard.press("Escape")
    assert page.evaluate(ON) and page.evaluate(FILLING) and page.evaluate(ACTIVE) is None
    until(page, lambda p: values(p)[("nom", None)], "Garde", "written by Échap")
    page.keyboard.press("Escape")
    page.wait_for_function(READING)
    assert page.evaluate(ON)
    page.keyboard.press("Escape")
    page.wait_for_function(OFF)


def test_no_command_runs_while_typing(page, ui):
    start(page, ui, lesson_pdf(3), pages=3)
    calls = []
    page.on("request", lambda r: calls.append(r.url) if "/save" in r.url or "/print" in r.url else None)
    click(page, 100, 240)
    page.keyboard.type("lsrcve 0123 +-")
    for name in ("Control+s", "Control+p", "F5", "ArrowLeft", "Home"):
        page.keyboard.press(name)
    assert area(page).input_value() == "lsrcve 0123 +-"
    assert page.evaluate(ON) and page.evaluate("Editor.presentation.page()") == 0 and not calls
    page.keyboard.press("Escape")


def test_the_letters_typed_with_nothing_open_run_no_command(page, ui):
    start(page, ui, e08_cocher_pdfs.form_pdf(), pages=3)
    x, y = e08_cocher_pdfs.BOXES[0][0][1]
    click(page, x, y)
    until(page, lambda p: len(ticks(p)), 1, "the tick")
    zoom = page.evaluate("Editor.state.zoom")
    page.keyboard.type("Camille Durand 3+0-e")
    assert page.evaluate(FILLING) and page.evaluate("[Editor.presentation.perRow(), Editor.presentation.tool()]") == [1, "fill"]
    assert page.evaluate("Editor.state.zoom") == zoom
    expect(page.locator("#e81-hint")).to_contain_text("Cliquez d'abord")
    page.keyboard.press("ArrowRight")
    page.wait_for_function("() => Editor.presentation.page() > 0")


def test_what_is_typed_is_written_when_the_mode_ends_under_it(page, ui):
    start(page, ui, e08_formulaires_pdfs.kinds_pdf())
    click(page, 300, 500)
    page.keyboard.type("Fin")
    page.evaluate("Editor.presentation.leave()")
    until(page, lambda p: [t["settings"]["text"] for t in texts(p)], ["Fin"], "the text")
    _enter(page)
    page.keyboard.press("e")
    page.wait_for_function(FILLING)
    control(page, "nom").click()
    page.keyboard.type("Nom")
    page.evaluate("Editor.presentation.leave()")
    until(page, lambda p: values(p)[("nom", None)], "Nom", "the field")


def test_the_letters_typed_before_the_text_opens_are_kept(page, ui):
    start(page, ui, lesson_pdf(3), pages=3)

    def late(route):
        page.wait_for_timeout(500)
        route.continue_()
    page.route("**/api/textlayer/list", late)
    click(page, 100, 240)
    page.keyboard.type("lsv 12x")
    page.keyboard.press("Backspace")
    expect(area(page)).to_have_value("lsv 12")
    page.keyboard.type(" fin")
    page.keyboard.press("Escape")
    click(page, 100, 280)   # left before it opens: written all the same
    page.keyboard.type("Vite")
    page.keyboard.press("Escape")
    until(page, lambda p: [t["settings"]["text"] for t in texts(p)], ["lsv 12 fin", "Vite"], "both texts")
    assert page.evaluate("Editor.presentation.page()") == 0 and page.evaluate(FILLING)
    page.unroute("**/api/textlayer/list")


def test_a_save_asked_meanwhile_holds_the_text(page, ui):
    start(page, ui, lesson_pdf())
    click(page, 100, 240)
    page.keyboard.type("En cours")
    assert page.evaluate("Editor.mayApplyTexts(true)") is True
    assert [t["settings"]["text"] for t in texts(page)] == ["En cours"]


# ---- 4. taken back, kept ---------------------------------------------------------------------------

def test_ctrl_z_takes_back_what_was_filled_and_nothing_older(page, ui):
    in_the_window(page)
    ui.open_bytes(page, "a-remplir.pdf", e08_formulaires_pdfs.kinds_pdf())
    ui.wait_open(page, "a-remplir.pdf", 1)
    page.evaluate("""async () => { const f = (await Editor.api('/api/overlay/fields'));
      const nom = f.fields.find((x) => x.name === 'nom');
      await Editor.api('/api/overlay/field', {json: {page: 0, xref: nom.xref, value: 'Avant', doc_token: f.doc_token}});
      await Editor.refresh(); }""")
    _enter(page)
    page.keyboard.press("e")
    page.wait_for_function(FILLING)
    control(page, "accord").click()
    until(page, lambda p: values(p)[("accord", None)], True, "the box")
    click(page, 300, 500)
    page.keyboard.type("Texte")
    page.keyboard.press("Escape")
    until(page, lambda p: len(texts(p)), 1, "the text")
    page.keyboard.press("Control+z")
    until(page, lambda p: len(texts(p)), 0, "the text taken back")
    assert values(page)[("accord", None)] is True
    for _ in range(4):
        key(page, "Control+z")
        page.wait_for_timeout(150)
    assert values(page)[("accord", None)] is False
    assert values(page)[("nom", None)] == "Avant", "done before the presentation: kept"


def test_what_is_filled_is_kept_without_a_question(page, ui):
    start(page, ui, e08_formulaires_pdfs.kinds_pdf())
    control(page, "nom").click()
    page.keyboard.type("Camille")
    for _ in range(3):
        page.keyboard.press("Escape")
    page.wait_for_function(OFF)
    page.wait_for_timeout(600)
    expect(page.locator("#e89-garder")).to_be_hidden()
    assert values(page)[("nom", None)] == "Camille"


def test_no_to_the_annotations_keeps_what_was_filled(page, ui):
    start(page, ui, e08_formulaires_pdfs.kinds_pdf())
    control(page, "nom").click()
    page.keyboard.type("Camille")
    page.keyboard.press("Escape")
    until(page, lambda p: values(p)[("nom", None)], "Camille", "the field")
    bar(page).get_by_role("button", name="Commenter").click()
    page.wait_for_function(READING)
    click(page, 400, 500)
    page.get_by_label("Texte du commentaire").fill("À revoir")
    page.keyboard.press("Control+Enter")
    until(page, lambda p: len(p.evaluate("Editor.api('/api/annoter/list')")["items"]), 1, "the comment")
    page.keyboard.press("e")
    page.wait_for_function(FILLING)
    page.wait_for_timeout(200)
    click(page, 300, 600)
    page.keyboard.type("Fait")
    for _ in range(3):
        page.keyboard.press("Escape")
    page.locator("#e89-garder").get_by_role("button", name="Non").click()
    until(page, lambda p: len(p.evaluate("Editor.api('/api/annoter/list')")["items"]), 0, "the comment taken back")
    assert values(page)[("nom", None)] == "Camille"
    assert [t["settings"]["text"] for t in texts(page)] == ["Fait"]


# ---- 6. the finger, the scripts, the rights ----------------------------------------------------------

def test_by_the_finger(finger_page, ui):  # noqa: F811
    page = finger_page
    in_the_window(page)
    ui.open_bytes(page, "a-remplir.pdf", e08_formulaires_pdfs.kinds_pdf())
    ui.wait_open(page, "a-remplir.pdf", 1)
    _enter(page)
    page.mouse.move(400, 300)
    b = bar(page).get_by_role("button", name="Modifier").bounding_box()
    tap(page, b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    page.wait_for_function(FILLING)
    tap(page, *aim(page, 58, 168))
    until(page, lambda p: values(p)[("accord", None)], True, "the box")
    tap(page, *aim(page, 150, 70))
    page.wait_for_function("() => document.activeElement.e08Field && document.activeElement.e08Field.name === 'nom'")
    page.keyboard.type("Doigt")
    tap(page, *aim(page, 300, 500))   # leaves the field, written, and opens a text
    until(page, lambda p: values(p)[("nom", None)], "Doigt", "the field")
    expect(area(page)).to_be_focused()
    page.keyboard.type("Ici")
    page.keyboard.press("Escape")
    until(page, lambda p: [t["settings"]["text"] for t in texts(p)], ["Ici"], "the text")
    # a finger that slides scrolls the page, and writes nothing
    x, y = aim(page, 300, 420)
    top = page.evaluate("document.getElementById('viewer').scrollTop")
    slide(page, (x, y), (x, y - 200))
    page.wait_for_timeout(300)
    assert page.evaluate("document.getElementById('viewer').scrollTop") > top + 50 and not area(page).count()


def test_the_scripts_of_the_file_follow_the_rules_of_the_editor(page, ui):
    start(page, ui, e08_formulaires_pdfs.javascript_calc_pdf())
    control(page, "montant").click()
    page.keyboard.type("3")
    page.keyboard.press("Escape")
    until(page, lambda p: bool(values(p)[("montant", None)]), True, "the amount")
    assert page.evaluate("EditorJavascript.state().allowed") is False


@pytest.mark.parametrize("rights,on", [(pymupdf.PDF_PERM_PRINT, False), (pymupdf.PDF_PERM_FORM, True)])
def test_a_file_that_forbids_it_says_so(page, ui, rights, on):
    doc = pymupdf.open("pdf", e08_formulaires_pdfs.kinds_pdf())
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="proprietaire", permissions=rights)
    start(page, ui, data, fill=False)
    page.keyboard.press("e")
    if not on:
        expect(page.locator("#e81-hint")).to_have_text("Les restrictions de ce PDF interdisent de le remplir")
        assert page.evaluate(READING)
        return
    page.wait_for_function(FILLING)
    expect(page.locator("#e81-hint")).to_contain_text("ne permettent que ses champs")
    click(page, 300, 500)
    page.wait_for_timeout(200)
    assert not area(page).count()
    control(page, "nom").click()
    page.keyboard.type("Oui")
    page.keyboard.press("Escape")
    until(page, lambda p: values(p)[("nom", None)], "Oui", "the field")
