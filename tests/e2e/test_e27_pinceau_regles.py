"""Step 27 from the page: the rules of the format painter in a case of « Texte » (recette 27, points 9
to 15).

The button after Souligné, reached by Tab; a double click keeps it; Échap releases it first and the
case stays; a space applies nothing; a drag gives the copy to the letters chosen; a click on the frame
of a case to its whole text; a click on a text at rest reopens it without applying, the next click
applies; an application makes the case « en attente » and writes nothing; Ctrl+Maj+C and Ctrl+Maj+V
on a case selected, free elsewhere; kept across pages, released when « Texte » or « Ajouter » is left;
with « Texte » armed, a click on the page lays a new case with nothing applied; a copy of a case is
applied in an open block.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e24_pdfs
from test_e27_pinceau_texte import (AREA, CASE, LABEL, arm, bar, brush, centre_of, click_char, lay, objects,
                                    open_doc, revision, spans)

_KEYS = """() => {
  window.__events = [];
  window.addEventListener('keydown', (e) => { if (e.ctrlKey && e.shiftKey && e.key.length === 1) window.__events.push(e); }, true);
}"""
_READ = "window.__events.map((e) => [e.key, e.defaultPrevented])"


def field(case):
    return case.get_by_role("textbox", name=AREA)


def _bold_word_case(page, ui, text="Alpha fort", fx=0.2, fy=0.2):
    case = lay(page, fx, fy, text)
    for _ in range(4):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    return case


def drag(page, a, b):
    # from the left edge of the first letter to the right edge of the last one
    ax, ay, bx, by = (round(v) for v in (a["l"] + 1, a["y"], b["r"] - 1, b["y"]))
    page.mouse.move(ax, ay)
    page.mouse.down()
    page.mouse.move((ax + bx) // 2, (ay + by) // 2, steps=3)
    page.mouse.move(bx, by, steps=3)
    page.mouse.up()


def char_at(page, root, frag, k=0):
    return page.evaluate("""([el, frag, k]) => {
      const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      for (let n = w.nextNode(); n; n = w.nextNode()) {
        const i = n.data.split(String.fromCharCode(160)).join(' ').indexOf(frag);
        if (i < 0) continue;
        const r = document.createRange(); r.setStart(n, i + k); r.setEnd(n, i + k + 1);
        const b = r.getBoundingClientRect();
        return {x: b.left + b.width / 2, y: b.top + b.height / 2, l: b.left, r: b.right};
      }
      return null; }""", [root.element_handle(), frag, k])


def test_button_after_souligne_by_tab_double_click_echap_space_drag_and_frame(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    first = _bold_word_case(page, ui)
    second = lay(page, 0.2, 0.5, "Beta mot, final")
    third = lay(page, 0.2, 0.7, "Gamma delta")
    click_char(page, field(first), "fort", 1)
    # point 9: in the group Style, after Souligné, reached by Tab, the label and tip of Corriger
    group = bar(page).get_by_role("group", name="Style")
    expect(group.get_by_role("button").last).to_have_accessible_name(LABEL)
    expect(brush(page)).to_have_attribute("title", LABEL)
    group.get_by_role("button", name="Souligné", exact=True).focus()
    page.keyboard.press("Tab")
    expect(brush(page)).to_be_focused()
    # point 10: a double click keeps it loaded (the caret kept as the focus went to the panel)
    brush(page).dblclick()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    expect(field(first)).to_have_class("e27-input e24-loaded")
    # point 11: a space applies nothing, still loaded
    before = spans(second)
    click_char(page, field(second), " mot", 0)
    assert spans(second) == before
    click_char(page, field(second), ",", 0)
    assert spans(second) == before
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    # a drag gives it to the letters chosen only
    drag(page, char_at(page, field(third), "delta", 1), char_at(page, field(third), "delta", 2))
    got = spans(third)
    assert [(s[0], s[3]) for s in got] == [("Gamma d", False), ("el", True), ("ta", False)], got
    # a click on the frame of a case: its whole text
    second.locator(".e03-grip").click()
    assert all(s[3] for s in spans(second)), spans(second)
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    # Échap releases first, the case stays; a second Échap closes it
    click_char(page, field(third), "Gamma", 1)
    page.keyboard.press("Escape")
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    expect(page.locator(CASE)).to_have_count(3)
    page.keyboard.press("Escape")
    expect(page.locator(CASE)).to_have_count(2)


def test_a_text_at_rest_reopens_without_applying_and_the_application_writes_nothing(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    lay(page, 0.2, 0.6, "Texte posé")
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(0)
    # the case closes before the page reads the document again (validateText, overlay.js): the
    # revision read below is the one after the refresh, which the message follows
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    source = _bold_word_case(page, ui)
    click_char(page, field(source), "fort", 1)
    brush(page).dblclick()
    rev = revision(page)
    obj = next(o for o in objects(page) if o["settings"]["text"] == "Texte posé")
    page.mouse.click(*centre_of(page, obj["rect"]))
    expect(page.locator(CASE)).to_have_count(2)
    reopened = page.locator(CASE).filter(has_text="Texte posé")
    assert not any(s[3] for s in spans(reopened)), spans(reopened)
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    # the next click in its field applies; the case is « en attente », nothing written
    click_char(page, field(reopened), "posé", 1)
    got = spans(reopened)
    assert [(s[0], s[3]) for s in got] == [("Texte ", False), ("posé", True)], got
    assert revision(page) == rev
    page.keyboard.press("Control+s")
    dialog = page.get_by_role("dialog", name="Appliquer les textes en attente\u00a0?")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("2 textes sont en attente")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(page.locator(CASE)).to_have_count(2)
    assert revision(page) == rev


def test_shortcuts_on_a_case_selected_and_free_elsewhere(page, ui):
    page.evaluate(_KEYS)
    open_doc(page, ui)
    arm(page, ui)
    first = _bold_word_case(page, ui, "Fort mot")
    page.keyboard.press("Home")
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowRight")
    bar(page).get_by_role("button", name="Italique", exact=True).click()
    second = lay(page, 0.2, 0.5, "Autre texte")
    # Ctrl+Maj+C on the case selected: the start of its text (« Fort », italic), not loaded
    first.locator(".e03-grip").click()
    expect(first).to_be_focused()
    page.keyboard.press("Control+Shift+C")
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    # Ctrl+Maj+V on the other case selected: its whole text
    second.locator(".e03-grip").click()
    expect(second).to_be_focused()
    page.keyboard.press("Control+Shift+V")
    got = spans(second)
    assert len(got) == 1 and got[0][4] is True and got[0][3] is False, got
    assert page.evaluate(_READ) == [["C", True], ["V", True]]
    # outside a case and an open block, both keys stay free
    page.evaluate("document.activeElement.blur()")
    assert page.evaluate("document.activeElement === document.body")
    page.keyboard.press("Control+Shift+V")
    page.keyboard.press("Control+Shift+C")
    assert page.evaluate(_READ)[-2:] == [["V", False], ["C", False]]


def test_kept_across_pages_released_by_the_tool_or_the_task_and_a_new_case_gets_nothing(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    source = _bold_word_case(page, ui)
    click_char(page, field(source), "fort", 1)
    brush(page).dblclick()
    # with « Texte » armed a click on the page lays a new case, nothing applied
    fresh = lay(page, 0.5, 0.8, "neuf")
    assert not any(s[3] for s in spans(fresh)), spans(fresh)
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    # another page: still loaded, a click on a word applies
    page.locator('.thumb[data-page="1"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "1")
    other = lay(page, 0.2, 0.3, "Page deux")
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    click_char(page, field(other), "deux", 1)
    assert [(s[0], s[3]) for s in spans(other)] == [("Page ", False), ("deux", True)], spans(other)
    # « Quitter » of the pill of « Texte »: released
    page.locator("#tool-pill").get_by_role("button", name="Quitter").click()
    click_char(page, field(other), "Page", 1)
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    brush(page).dblclick()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    # another task: released
    page.locator('#rail button[data-task="corriger"]').click()
    page.locator('#rail button[data-task="ajouter"]').click()
    click_char(page, field(other), "Page", 1)
    expect(brush(page)).to_have_attribute("aria-pressed", "false")


def test_a_copy_of_a_case_applies_in_an_open_block(page, ui):
    open_doc(page, ui, e24_pdfs.build(), "pinceau.pdf", pages=2)
    arm(page, ui)
    case = _bold_word_case(page, ui, "Alpha fort", 0.3, 0.6)
    click_char(page, field(case), "fort", 1)
    page.keyboard.press("Control+Shift+C")
    page.once("dialog", lambda d: d.accept())
    button = ui.command(page, "Modifier le paragraphe")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    blocks = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: 0}})")["blocks"]
    rect = next(b for b in blocks if b["text"].startswith("Un autre"))["display_rect"]
    page.mouse.click(*centre_of(page, rect))
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    click_char(page, zone, "autre", 2)
    page.keyboard.press("Control+Shift+V")
    got = page.evaluate("""() => [...document.querySelectorAll('.e07-zone .e07-span')].find((s) => s.textContent === 'autre')
      .dataset.font""")
    assert got == spans(case)[1][1], (got, spans(case))
