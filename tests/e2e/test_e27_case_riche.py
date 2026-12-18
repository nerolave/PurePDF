"""Step 27 from the page: a case of « Texte » is rich (recette 27, points 1, 2, 4, 7 and 8).

The panel acts on the letters chosen, or on the whole case; Ctrl+G at the caret; the panel says the
formatting at the caret; a case selected takes a setting on its whole text; a paste is plain text in
the style of the caret; the case grows; « Valider » unchanged writes nothing, a change of one passage
writes « Modification du texte »; Ctrl+Z and Ctrl+Y in the field walk the typing and each change of
formatting; Suppr and Ctrl+Suppr in the field; Suppr on the case selected then Ctrl+Z gives back each
passage with its formatting.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e27_pinceau_texte import AREA, CASE, arm, bar, centre_of, click_char, lay, objects, open_doc, revision, spans


def field(case):
    return case.get_by_role("textbox", name=AREA)


def pressed(page, name):
    return bar(page).get_by_role("button", name=name, exact=True).get_attribute("aria-pressed")


def test_settings_on_the_letters_chosen_or_the_whole_case_and_the_panel_at_the_caret(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Un deux")
    # no selection: the size goes to the whole text
    bar(page).get_by_label("Taille").fill("20")
    assert {s[2] for s in spans(case)} == {20.0}, spans(case)
    # Ctrl+G at the caret: the text typed next is bold, the rest stays as it was
    field(case).press("End")
    field(case).press("Control+g")
    field(case).press_sequentially(" trois")
    got = spans(case)
    assert [(s[0], s[3]) for s in got] == [("Un deux", False), (" trois", True)], got
    # the panel says the formatting at the caret
    click_char(page, field(case), "Un", 0)
    expect(bar(page).get_by_role("button", name="Gras", exact=True)).to_have_attribute("aria-pressed", "false")
    click_char(page, field(case), "trois", 2)
    expect(bar(page).get_by_role("button", name="Gras", exact=True)).to_have_attribute("aria-pressed", "true")
    # the alignment is the case's: one for the whole field
    bar(page).get_by_role("button", name="Centrer", exact=True).click()
    assert field(case).evaluate("(e) => e.style.textAlign") == "center"
    # a case selected (a click on its grip): Italique on its whole text
    case.locator(".e03-grip").click()
    expect(case).to_be_focused()
    bar(page).get_by_role("button", name="Italique", exact=True).click()
    assert all(s[4] for s in spans(case)), spans(case)
    assert [(s[0], s[3]) for s in spans(case)] == [("Un deux", False), (" trois", True)]


def test_paste_is_plain_text_in_the_style_of_the_caret_and_the_case_grows(page, ui):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "ab")
    field(case).press("Shift+ArrowLeft")
    field(case).press("Control+b")
    field(case).press("End")
    box = field(case).bounding_box()
    page.evaluate("navigator.clipboard.writeText('X' + String.fromCharCode(0x200b) + 'Y' + String.fromCharCode(0x200f) + 'Z suite longue de mots')")
    field(case).press("Control+v")
    got = spans(case)
    assert [(s[0], s[3]) for s in got] == [("a", False), ("bXYZ suite longue de mots", True)], got
    assert not case.evaluate("(e) => e.querySelector('[role=textbox]').querySelector(':not(.e07-span):not(br)')")
    wider = field(case).bounding_box()
    assert wider["width"] > box["width"] + 5, (box, wider)
    field(case).press("Enter")
    field(case).press_sequentially("c")
    taller = field(case).bounding_box()
    assert taller["height"] > wider["height"] * 1.5, (wider, taller)
    assert field(case).inner_text().replace(" ", " ").split("\n")[:2] == ["abXYZ suite longue de mots", "c"]


def _reopen(page, text):
    obj = next(o for o in objects(page) if o["settings"]["text"] == text)
    page.mouse.click(*centre_of(page, obj["rect"]))
    expect(page.locator(CASE)).to_have_count(1)
    return page.locator(CASE)


def test_valider_unchanged_writes_nothing_and_one_passage_changed_writes_a_modification(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Un mot gras")
    for _ in range(4):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(0)
    # the case closes before the page reads the document again (validateText, overlay.js): the
    # revision is read once the refresh is done, which the message follows
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    rev = revision(page)
    label = page.evaluate("Editor.state.doc.undo_label")
    case = _reopen(page, "Un mot gras")
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(0)
    assert revision(page) == rev
    # read from the server too: nothing written, the history as it was
    server = page.evaluate("Editor.api('/api/document').then((d) => [d.revision, d.undo_label])")
    assert server == [rev, label], (server, rev, label)
    case = _reopen(page, "Un mot gras")
    click_char(page, field(case), "Un", 1)
    page.keyboard.press("Home")
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowRight")
    bar(page).get_by_role("button", name="Italique", exact=True).click()
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("Texte modifié.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Modification du texte"
    again = spans(_reopen(page, "Un mot gras"))
    assert [(s[0], s[3], s[4]) for s in again] == [("Un", False, True), (" mot ", False, False), ("gras", True, False)], again


def test_ctrl_z_and_ctrl_y_in_the_field_walk_typing_and_each_change_of_formatting(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Alpha")
    other = lay(page, 0.2, 0.6, "Beta")
    click_char(page, field(case), "Alpha", 4)
    page.keyboard.press("End")
    page.keyboard.press("Shift+Home")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    bar(page).get_by_label("Taille").fill("18")
    assert spans(case)[0][2:4] == [18.0, True]
    field(case).press("Control+z")
    assert spans(case)[0][2:4] == [12.0, True], spans(case)
    field(case).press("Control+z")
    assert spans(case)[0][2:4] == [12.0, False], spans(case)
    field(case).press("Control+z")
    assert field(case).inner_text() == "", field(case).inner_text()
    field(case).press("Control+y")
    field(case).press("Control+y")
    assert spans(case)[0][:4] == ["Alpha", spans(case)[0][1], 12.0, True], spans(case)
    # the other case is untouched
    assert [s[0] for s in spans(other)] == ["Beta"]


def test_suppr_and_ctrl_suppr_in_the_field_then_suppr_on_the_case_and_ctrl_z(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Un deux trois")
    page.keyboard.press("Home")
    page.keyboard.press("Delete")
    expect(field(case)).to_have_text("n deux trois")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Control+Delete")
    assert field(case).inner_text().replace(" ", " ") in ("n trois", "n  trois"), field(case).inner_text()
    page.keyboard.press("End")
    page.keyboard.press("Shift+ArrowLeft")
    page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Souligné", exact=True).click()
    shown = spans(case)
    assert shown[-1][0] == "is" and shown[-1][5] is True, shown
    case.locator(".e03-grip").click()
    expect(case).to_be_focused()
    page.keyboard.press("Delete")
    expect(page.locator(CASE)).to_have_count(0)
    page.keyboard.press("Control+z")
    expect(page.locator(CASE)).to_have_count(1)
    assert spans(page.locator(CASE)) == shown
