"""Step 26 from the page: Suppr on the case of « Texte » selected by a click on its frame
(recette 26, points 1 to 12 and 17).

The page is driven as a user does: « Texte » armed, clicks on the page, typing, a click on the grip
« Déplacer » of a case (its frame), the keys Suppr, Ctrl+Z, Ctrl+Y, the button « Annuler » of the
bar; a blue text reopened by a click, Suppr on it; the typing in the case and in the panel. The
texts are read back by /api/textlayer/list and the history by Editor.state.doc; every request
sent to /api/textlayer/ is recorded.

The first three tests are the three of point 15, each red on the code before the step (1da04a8).
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e21_question_en_attente as Q

CASE = ".e21-case"
SELECTED = "Texte supprimé."


def textlayer_requests(page):
    """Every request of the page to /api/textlayer/ from now on (the list read by the test too)."""
    sent = []
    page.on("request", lambda r: sent.append(r.url) if "/api/textlayer/" in r.url else None)
    return sent


def the_case(page, text):
    """The case whose field holds `text`."""
    found = page.evaluate("""(t) => [...document.querySelectorAll('.e21-case')]
        .filter((c) => c.querySelector('.e27-input').value === t).map((c) => c.dataset.case)""", text)
    if len(found) != 1:
        raise RuntimeError(f"one case holding {text!r} expected, found {found}")
    return page.locator(f'{CASE}[data-case="{found[0]}"]')


def select(case):
    """A click on the grip « Déplacer » of the case: the case is selected (the focus on itself)."""
    case.get_by_text("Déplacer", exact=True).click()
    expect(case).to_be_focused()
    expect(case).to_have_class(lambda_class("e21-active"))


def lambda_class(name):
    import re
    return re.compile(r"(^|\s)" + re.escape(name) + r"(\s|$)")


def frame_style(case):
    return case.evaluate("""(e) => { const s = getComputedStyle(e);
        return [s.outlineStyle, s.outlineWidth, s.outlineColor, s.boxShadow].join(' | '); }""")


def history(page):
    doc = T._doc(page)
    return (doc["revision"], doc["undo_label"], doc["redo_label"], doc["can_undo"])


def messages(page):
    return page.locator(".message").all_inner_texts()


def no_effect(page, sent, before_history, before_messages, objects=None):
    page.wait_for_timeout(600)  # a request sent by the key would be on its way by now
    assert sent == [], sent
    assert history(page) == before_history
    assert messages(page) == before_messages
    if objects is not None:
        assert T._objects(page) == objects


def lay_formatted(page, ui, fx, fy, text):
    area = C.lay(page, fx, fy, text)
    fmt = C.fmt(page)
    fmt.get_by_label("Taille").fill("20")
    fmt.get_by_role("button", name="Gras").click()
    fmt.get_by_role("button", name="Italique").click()
    fmt.get_by_role("button", name="Souligné").click()
    fmt.get_by_label("Couleur", exact=True).fill("#1e7a32")
    return area


def case_state(page, case):
    """What the case shows: page, place on the screen, text, formatting."""
    box = case.bounding_box()
    area = case.locator(".e27-input")
    # step 27: the field is rich, the formatting is also the one of each passage of its letters
    style = area.evaluate("""(a) => { const css = (e) => { const s = getComputedStyle(e);
        return [s.fontFamily, s.fontSize, s.fontWeight, s.fontStyle, s.textDecorationLine, s.color,
                s.textAlign, s.lineHeight].join(' | '); };
        return [css(a), ...[...a.querySelectorAll('.e07-span')].map((s) => s.textContent + ' : ' + css(s))]
          .join(' || '); }""")
    return (page.evaluate("Editor.state.page"), round(box["x"]), round(box["y"]), area.evaluate("(e) => e.value"), style)


# ---- point 15, test 1: Suppr on a case selected removes it, Ctrl+Z gives it back -------------------

def test_suppr_on_a_selected_new_case_removes_it_and_ctrl_z_gives_it_back(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Reste")
    lay_formatted(page, ui, 0.4, 0.6, "Partira")
    case = the_case(page, "Partira")
    typing_style = frame_style(case)
    # point 1: the click on the frame selects the case, no caret left in its field
    select(case)
    assert page.evaluate("document.activeElement === document.querySelector('.e21-case.e21-active')")
    expect(case.locator(".e27-input")).not_to_be_focused()
    expect(C.fmt(page).get_by_label("Taille")).to_have_value("20")
    # point 3: the frame of the case selected differs from the case active being typed into
    assert frame_style(case) != typing_style
    before = case_state(page, case)
    revision = history(page)
    sent = textlayer_requests(page)
    # point 5: Suppr closes it without a question, nothing written, the history unchanged
    page.keyboard.press("Delete")
    expect(page.locator(".message.success").last).to_have_text(SELECTED)
    expect(page.locator(CASE)).to_have_count(1)
    assert C.shown_cases(page) == ["Reste"]
    page.wait_for_timeout(400)
    assert sent == [] and history(page) == revision
    # point 7: Ctrl+Z out of a field gives it back, orange, in progress
    expect(page.locator("#btn-undo")).to_be_enabled()
    page.keyboard.press("Control+z")
    expect(page.locator(CASE)).to_have_count(2)
    back = the_case(page, "Partira")
    assert case_state(page, back) == before
    assert C.outline(back) == C.ORANGE
    assert sent == [] and history(page) == revision
    # Ctrl+Y just after removes it again
    page.evaluate("document.activeElement.blur()")  # Ctrl+Y in the field would redo its typing
    page.keyboard.press("Control+y")
    expect(page.locator(CASE)).to_have_count(1)
    # the button « Annuler » of the bar gives it back too
    page.locator("#btn-undo").click()
    expect(page.locator(CASE)).to_have_count(2)
    back = the_case(page, "Partira")
    assert case_state(page, back) == before
    # it counts in the question of the texts in progress (step 21)
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    Q.asked(page, "page 1", 2, cancel=False)
    page.keyboard.press("Escape")
    expect(page.locator(Q.DIALOG)).to_be_hidden()
    assert sent == [] and history(page) == revision
    # removed again, then a gesture changes the document: Ctrl+Z undoes the history, no case back
    select(back)
    page.keyboard.press("Delete")
    expect(page.locator(CASE)).to_have_count(1)
    the_case(page, "Reste").locator(".e27-input").click()
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    expect(page.locator(CASE)).to_have_count(0)
    page.keyboard.press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")
    expect(page.locator(CASE)).to_have_count(0)
    assert not C.editable(page)


# ---- point 15, test 2: Suppr in the typing, after the selection, removes a character -------------

def test_suppr_in_the_field_after_the_selection_removes_a_character(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Abc def")
    case = the_case(page, "Abc def")
    select(case)
    area = case.locator(".e27-input")
    area.click()
    expect(area).to_be_focused()
    expect(case).not_to_be_focused()
    revision = history(page)
    shown = messages(page)
    sent = textlayer_requests(page)
    page.keyboard.press("Home")
    page.keyboard.press("Delete")
    expect(area).to_have_js_property("value", "bc def")
    page.keyboard.press("End")
    page.keyboard.press("Delete")  # at the end of the text: nothing
    expect(area).to_have_js_property("value", "bc def")
    # point 12: Ctrl+Suppr in the field removes the word after the caret, as in Windows
    page.keyboard.press("Home")
    page.keyboard.press("Control+Delete")
    expect(area).not_to_have_js_property("value", "bc def")
    assert area.evaluate("(e) => e.value").endswith("def") and "bc" not in area.evaluate("(e) => e.value")
    expect(page.locator(CASE)).to_have_count(1)
    expect(case).to_have_class(lambda_class("e21-active"))
    no_effect(page, sent, revision, shown)


# ---- point 15, test 3: Suppr without a selection does nothing -------------------------------------

def test_suppr_without_a_selection_on_a_reopened_case_does_nothing(page, ui):
    T._open(page, ui)
    T._add(page, ui, "Gardé")
    page.keyboard.press("Escape")  # « Texte » disarmed
    expect(ui.command(page, "Texte")).to_have_attribute("aria-pressed", "false")
    obj = T._one(page, "Gardé")
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    expect(page.get_by_label(T.AREA)).to_be_focused()
    objects = T._objects(page)
    revision = history(page)
    shown = messages(page)
    sent = textlayer_requests(page)
    # a click on the page away from the case: it stays open, no longer active (point 4)
    T._click_at(page, 0.8, 0.85)
    expect(page.get_by_label(T.AREA)).not_to_be_focused()
    page.keyboard.press("Delete")
    no_effect(page, sent, revision, shown, objects)
    expect(page.locator(CASE)).to_have_count(1)
    expect(page.locator(CASE)).not_to_have_class(lambda_class("e21-active"))
    expect(page.get_by_label(T.AREA)).to_have_js_property("value", "Gardé")


# ---- points 6 and 8: Suppr on a reopened case selected, Ctrl+Z, Ctrl+Y ---------------------------

def test_suppr_on_a_selected_reopened_case_removes_the_text_and_ctrl_z_gives_it_back(page, ui):
    T._open(page, ui)
    T._add(page, ui, "Retouché", bold=True)
    page.keyboard.press("Escape")
    obj = T._one(page, "Retouché")
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    area = page.get_by_label(T.AREA)
    expect(area).to_be_focused()
    area.press("End")
    area.press_sequentially(" perdu")
    case = page.locator(CASE)
    # point 17 holds for a reopened case too, the button keeps its tooltip (point 14)
    expect(C.fmt(page).locator("footer p")).to_have_text(HINT_TEXT)
    expect(C.fmt(page).get_by_role("button", name="Supprimer")).to_have_attribute("title", "Supprimer ce texte (Suppr)")
    select(case)
    page.keyboard.press("Delete")
    expect(page.locator(".message.success").last).to_have_text(SELECTED)
    page.wait_for_function("Editor.state.doc.undo_label === 'Suppression du texte'")
    expect(page.locator(CASE)).to_have_count(0)
    assert not C.editable(page)
    page.keyboard.press("Control+z")
    page.wait_for_function("Editor.state.doc.undo_label === 'Ajout de texte'")
    assert T._one(page, "Retouché")["settings"] == obj["settings"]
    page.keyboard.press("Control+y")
    page.wait_for_function("Editor.state.doc.undo_label === 'Suppression du texte'")
    assert not C.editable(page)


# ---- points 10 to 12: other fields, modifiers, the focus elsewhere --------------------------------

def test_suppr_elsewhere_and_with_modifiers_touches_no_case(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Intacte")
    case = the_case(page, "Intacte")
    select(case)
    revision = history(page)
    shown = messages(page)
    sent = textlayer_requests(page)
    # point 12: Suppr with Ctrl, Maj or Alt
    for keys in ("Control+Delete", "Shift+Delete", "Alt+Delete"):
        page.keyboard.press(keys)
        expect(page.locator(CASE)).to_have_count(1)
    # point 10: a field of the panel of the active case
    size = C.fmt(page).get_by_label("Taille")
    size.click()
    page.keyboard.press("Home")
    page.keyboard.press("Delete")
    expect(size).to_have_value("2")
    # point 11: the active case whose focus is on the body, or on a button
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Delete")
    page.locator("#btn-fit").focus()
    page.keyboard.press("Delete")
    expect(page.locator(CASE)).to_have_count(1)
    expect(case.locator(".e27-input")).to_have_js_property("value", "Intacte")
    no_effect(page, sent, revision, shown)
    # point 4: a button of the bar takes the selection away
    select(case)
    page.locator("#btn-fit").click()
    expect(case).not_to_be_focused()
    page.keyboard.press("Delete")
    expect(page.locator(CASE)).to_have_count(1)
    # a thumbnail that has the focus keeps its own Suppr (it removes the pages, step 08)
    select(case)
    page.locator('.thumb[data-page="2"]').click()
    page.keyboard.press("Delete")
    expect(page.locator("#doc-pages")).to_have_text("2 pages")
    T._go(page, 0)
    expect(case).to_be_visible()
    expect(case.locator(".e27-input")).to_have_js_property("value", "Intacte")


# ---- points 1, 2 and 4: the grip, Tab, the click on the page --------------------------------------

def test_grip_drag_selects_tab_enters_the_field_and_a_click_on_the_page(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Mobile")
    case = the_case(page, "Mobile")
    grip = case.get_by_text("Déplacer", exact=True)
    start = case.bounding_box()
    g = grip.bounding_box()
    gx, gy = g["x"] + g["width"] / 2, g["y"] + g["height"] / 2
    page.mouse.move(gx, gy)
    page.mouse.down()
    page.mouse.move(gx + 60, gy + 40, steps=4)
    page.mouse.up()
    moved = case.bounding_box()
    assert abs(moved["x"] - start["x"] - 60) < 3 and abs(moved["y"] - start["y"] - 40) < 3, (start, moved)
    expect(case).to_be_focused()  # after a drag, the case is selected
    # Tab enters the field (step 21), out of the selection
    page.keyboard.press("Tab")
    expect(case.locator(".e27-input")).to_be_focused()
    # armed, a click on the page lays a new case in typing
    C.lay(page, 0.6, 0.7, "Neuve")
    # disarmed, a click on the page away from any case makes none active, none closed
    page.keyboard.press("Escape")  # Échap in the new case closes it alone
    expect(page.locator(CASE)).to_have_count(1)
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Escape")  # Échap out of a case disarms « Texte »
    expect(ui.command(page, "Texte")).to_have_attribute("aria-pressed", "false")
    select(case)
    T._click_at(page, 0.8, 0.8)
    expect(page.locator(CASE)).to_have_count(1)
    expect(case).not_to_have_class(lambda_class("e21-active"))
    expect(case.locator(".e27-input")).to_have_js_property("value", "Mobile")
    # a click in the field puts the caret there: active, in typing, not selected
    case.locator(".e27-input").click()
    expect(case.locator(".e27-input")).to_be_focused()
    expect(case).to_have_class(lambda_class("e21-active"))


# ---- point 3 in the two themes ------------------------------------------------------------------

def test_selected_frame_differs_from_the_typing_frame_in_both_themes(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Thème")
    case = the_case(page, "Thème")
    for _ in range(2):
        case.locator(".e27-input").click()
        typing = frame_style(case)
        select(case)
        assert frame_style(case) != typing, typing
        page.locator("#btn-theme").click()


# ---- point 17: the line of help of the panel ------------------------------------------------------

HINT_TEXT = "Ctrl+Entrée valide, Échap annule, Suppr supprime la case sélectionnée (clic sur son cadre)."


def test_help_line_of_a_case_says_suppr_and_the_blocks_of_corriger_do_not(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Aide")
    line = C.fmt(page).locator("footer p")
    expect(line).to_have_text(HINT_TEXT)
    assert line.locator("kbd").all_inner_texts() == ["Ctrl+Entrée", "Échap", "Suppr"]
    select(the_case(page, "Aide"))
    expect(line).to_have_text(HINT_TEXT)
    # a block of « Modifier la ligne »: the line without Suppr
    from fixtures import e07_pdfs
    page.keyboard.press("Escape")  # Échap on the case selected closes it
    expect(page.locator(CASE)).to_have_count(0)
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    tool = ui.command(page, "Modifier la ligne")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    lines = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")["blocks"]
    rect = lines[0]["display_rect"]
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    page.locator("#page-image").click(position={"x": (rect[0] + rect[2]) / 2 * s, "y": (rect[1] + rect[3]) / 2 * s})
    expect(page.locator(".e07-zone")).to_be_visible()
    line = C.fmt(page).locator("footer p")
    expect(line).to_have_text("Ctrl+Entrée valide, Échap annule.")
    assert line.locator("kbd").all_inner_texts() == ["Ctrl+Entrée", "Échap"]
