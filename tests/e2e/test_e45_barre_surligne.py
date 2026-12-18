"""Step 45 from the page: « Barré » and « Surligné » in the formatting panel (recette 45).

The buttons sit right of the group « Style », in the cases of « Texte » and in the open zone of
« Modifier la ligne », each with its tooltip, its name, aria-pressed and its shortcut; the palette of
the highlight is attached to its arrow, yellow first, the colour chosen kept for the session; the field
shows the line and the fill while typing; a case reopened gives its styles back; the format painter
copies them; « Modifier la ligne » leaves no fill nor line under a line written again.
"""

from __future__ import annotations

from playwright.sync_api import expect

from app.engine import document
from fixtures import e07_pdfs
from test_e07_parcours import analysis, open_case, tool, zone
from test_e27_pinceau_texte import AREA, CASE, arm, bar, brush, centre_of, click_char, lay, objects, open_doc

YELLOW, GREEN, PINK, BLUE = "#fff176", "#c5e1a5", "#f8bbd0", "#b3e5fc"

# [text, strike, highlight, underline] of each passage shown in the field of `el`
_STYLES = """(el) => [...el.querySelectorAll('.e07-span')].map((s) => [s.textContent.split(String.fromCharCode(160)).join(' ')
  .split(String.fromCharCode(0x200b)).join(''), s.dataset.strike === 'true', s.dataset.highlight || null,
  s.dataset.underline === 'true']).filter((p) => p[0] !== '')"""


def styles(el):
    return el.evaluate(_STYLES)


def button(page, name):
    return bar(page).get_by_role("button", name=name, exact=True)


def field(case):
    return case.get_by_role("textbox", name=AREA)


def select_last(page, n):
    for _ in range(n):
        page.keyboard.press("Shift+ArrowLeft")


def drawings(n=0):
    with document.locked() as doc:
        return doc[n].get_drawings()


def fills(color, n=0):
    """The filled rectangles of the colour `color` (#rrggbb) on page n."""
    want = tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    out = []
    for d in drawings(n):
        f = d.get("fill")
        if f and all(abs(a - b) < 0.02 for a, b in zip(f, want)):
            out.append(d["rect"])
    return out


def strokes(n=0):
    return [d for d in drawings(n) if d.get("color") is not None and not d.get("fill")]


# ---- the buttons, their state and their shortcuts -------------------------------------------------

def test_buttons_after_souligne_with_tooltip_name_state_and_shortcut_in_a_case(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    lay(page, 0.2, 0.2, "Un mot")
    group = bar(page).get_by_role("group", name="Barré et surligné")
    expect(group).to_be_visible()
    for name, title in (("Barré", "Barré (Ctrl+Maj+X)"), ("Surligné", "Surligné (Ctrl+Maj+H)"),
                        ("Teinte du surlignage", "Teinte du surlignage")):
        b = group.get_by_role("button", name=name, exact=True)
        expect(b).to_be_visible()
        expect(b).to_have_attribute("title", title)
    expect(button(page, "Barré")).to_have_attribute("aria-pressed", "false")
    expect(button(page, "Surligné")).to_have_attribute("aria-pressed", "false")
    # right after the group Style, on its row
    style = bar(page).get_by_role("group", name="Style").bounding_box()
    mine = group.bounding_box()
    assert mine["x"] >= style["x"] + style["width"] - 1 and abs(mine["y"] - style["y"]) < 4, (style, mine)
    # the painter stays the last button of Style
    assert bar(page).get_by_role("group", name="Style").get_by_role("button").last.get_attribute("aria-label") \
        == brush(page).get_attribute("aria-label")


def test_barre_and_surligne_on_a_selection_cumulate_with_souligne_and_are_written(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Un mot fort")
    select_last(page, 4)
    button(page, "Souligné").click()
    button(page, "Barré").click()
    button(page, "Surligné").click()
    expect(button(page, "Barré")).to_have_attribute("aria-pressed", "true")
    expect(button(page, "Surligné")).to_have_attribute("aria-pressed", "true")
    assert styles(case) == [["Un mot ", False, None, False], ["fort", True, YELLOW, True]], styles(case)
    sp = case.locator(".e07-span", has_text="fort")
    deco = sp.evaluate("(e) => getComputedStyle(e).textDecorationLine")
    assert "line-through" in deco and "underline" in deco, deco
    assert sp.evaluate("(e) => getComputedStyle(e).backgroundColor") == "rgb(255, 241, 118)"
    button(page, "Valider").click()
    expect(page.locator(CASE)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    obj = next(o for o in objects(page) if o["settings"]["text"] == "Un mot fort")
    runs = obj["settings"]["runs"]
    assert [(r["text"], r.get("strike", False), r.get("highlight")) for r in runs] == [
        ("Un mot ", False, None), ("fort", True, YELLOW)], runs
    assert fills(YELLOW), drawings()
    # reopened: the styles come back, and the buttons say them at the caret
    page.mouse.click(*centre_of(page, obj["rect"]))
    expect(page.locator(CASE)).to_have_count(1)
    again = page.locator(CASE)
    assert styles(again) == [["Un mot ", False, None, False], ["fort", True, YELLOW, True]], styles(again)
    click_char(page, field(again), "fort", 2)
    expect(button(page, "Barré")).to_have_attribute("aria-pressed", "true")
    expect(button(page, "Surligné")).to_have_attribute("aria-pressed", "true")
    click_char(page, field(again), "Un", 0)
    expect(button(page, "Barré")).to_have_attribute("aria-pressed", "false")
    expect(button(page, "Surligné")).to_have_attribute("aria-pressed", "false")
    # removed again: written without any fill
    page.keyboard.press("Control+a")
    button(page, "Surligné").click()  # mixed: the first click highlights all, the second removes
    if button(page, "Surligné").get_attribute("aria-pressed") == "true":
        button(page, "Surligné").click()
    assert all(s[2] is None for s in styles(again)), styles(again)
    button(page, "Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Texte modifié.")
    assert not fills(YELLOW), drawings()


def test_shortcuts_at_the_caret_show_the_line_and_the_fill_while_typing(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Avant")
    field(case).press("Control+Shift+X")
    field(case).press_sequentially(" barre")
    expect(button(page, "Barré")).to_have_attribute("aria-pressed", "true")
    field(case).press("Control+Shift+X")
    field(case).press("Control+Shift+H")
    field(case).press_sequentially(" fond")
    expect(button(page, "Surligné")).to_have_attribute("aria-pressed", "true")
    got = styles(case)
    assert got == [["Avant", False, None, False], [" barre", True, None, False], [" fond", False, YELLOW, False]], got
    struck = case.locator(".e07-span", has_text="barre")
    assert "line-through" in struck.evaluate("(e) => getComputedStyle(e).textDecorationLine")
    filled = case.locator(".e07-span", has_text="fond")
    assert filled.evaluate("(e) => getComputedStyle(e).backgroundColor") == "rgb(255, 241, 118)"
    # the case is still open: the shortcuts did not leave the field
    expect(field(case)).to_be_focused()


# ---- the palette ------------------------------------------------------------------------------------

def test_palette_four_colours_yellow_first_escape_closes_and_the_colour_is_kept(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Un vert")
    more = button(page, "Teinte du surlignage")
    expect(more).to_have_attribute("aria-expanded", "false")
    more.click()
    expect(more).to_have_attribute("aria-expanded", "true")
    pop = bar(page).get_by_role("group", name="Teintes du surlignage")
    expect(pop).to_be_visible()
    names = [b.get_attribute("aria-label") for b in pop.get_by_role("button").all()]
    assert names == ["Jaune", "Vert", "Rose", "Bleu"], names
    expect(pop.get_by_role("button", name="Jaune")).to_have_attribute("aria-pressed", "true")
    # Échap closes the palette only: nothing changes, the case stays open
    page.keyboard.press("Escape")
    expect(pop).to_be_hidden()
    expect(more).to_be_focused()
    expect(page.locator(CASE)).to_have_count(1)
    assert all(s[2] is None for s in styles(case)), styles(case)
    # a colour chosen highlights the selection in it and closes the palette
    click_char(page, field(case), "vert", 3)
    page.keyboard.press("End")
    select_last(page, 4)
    more.click()
    pop.get_by_role("button", name="Vert").click()
    expect(pop).to_be_hidden()
    assert styles(case) == [["Un ", False, None, False], ["vert", False, GREEN, False]], styles(case)
    button(page, "Valider").click()
    expect(page.locator(CASE)).to_have_count(0)
    # kept for the session: the next case highlights in green at the first click of Surligné
    other = lay(page, 0.2, 0.5, "Encore")
    page.keyboard.press("Control+a")
    button(page, "Surligné").click()
    assert styles(other) == [["Encore", False, GREEN, False]], styles(other)
    button(page, "Teinte du surlignage").click()
    expect(bar(page).get_by_role("group", name="Teintes du surlignage").get_by_role("button", name="Vert")) \
        .to_have_attribute("aria-pressed", "true")


# ---- the format painter -----------------------------------------------------------------------------

def test_painter_copies_strike_and_highlight(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    first = lay(page, 0.2, 0.2, "Alpha fort")
    select_last(page, 4)
    button(page, "Barré").click()
    button(page, "Surligné").click()
    second = lay(page, 0.2, 0.5, "Beta mot final")
    click_char(page, field(first), "fort", 1)
    brush(page).click()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    click_char(page, field(second), "mot", 1)
    got = styles(second)
    assert got == [["Beta ", False, None, False], ["mot", True, YELLOW, False], [" final", False, None, False]], got


# ---- Modifier la ligne -------------------------------------------------------------------------------

def test_modifier_la_ligne_writes_the_styles_then_rewrites_without_any_orphan(page, ui):
    open_case(page, ui, "rapport")
    a = analysis(page)
    tool(page, "Modifier la ligne", ui=ui)
    line = a["blocks"][2]["lines"][1]
    img = page.locator("#page-image")
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")

    def click_line():
        box = img.bounding_box()
        s = box["width"] / width
        r = line["display_rect"]
        img.click(position={"x": (r[0] + r[2]) / 2 * s, "y": (r[1] + r[3]) / 2 * s})
        expect(zone(page)).to_be_visible()

    before = len(strokes())
    click_line()
    group = bar(page).get_by_role("group", name="Barré et surligné")
    expect(group.get_by_role("button", name="Barré", exact=True)).to_be_visible()
    zone(page).click()
    page.keyboard.press("Control+a")
    page.keyboard.type("ligne barrée et surlignée")
    page.keyboard.press("Control+a")
    button(page, "Barré").click()
    more = button(page, "Teinte du surlignage")
    more.click()
    bar(page).get_by_role("group", name="Teintes du surlignage").get_by_role("button", name="Rose").click()
    assert styles(zone(page)) == [["ligne barrée et surlignée", True, PINK, False]], styles(zone(page))
    button(page, "Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Ligne modifiée.")
    assert fills(PINK), drawings()
    assert len(strokes()) == before + 1, (before, strokes())
    lines = [ln["text"] for ln in analysis(page)["blocks"][2]["lines"]]
    assert lines[1] == "ligne barrée et surlignée", lines
    # written again without the styles: no fill nor line left under it
    line = next(ln for ln in analysis(page)["blocks"][2]["lines"] if ln["text"] == "ligne barrée et surlignée")
    click_line()
    # the line read again from the page gives its styles back (B04): the marked line and fill of
    # step 45 are read letter by letter, the buttons pressed at the caret
    assert styles(zone(page)) == [["ligne barrée et surlignée", True, PINK, False]], styles(zone(page))
    zone(page).click()
    page.keyboard.press("Control+a")
    expect(button(page, "Barré")).to_have_attribute("aria-pressed", "true")
    expect(button(page, "Surligné")).to_have_attribute("aria-pressed", "true")
    # both released on the whole line, then a new text typed over it
    button(page, "Barré").click()
    button(page, "Surligné").click()
    expect(button(page, "Barré")).to_have_attribute("aria-pressed", "false")
    expect(button(page, "Surligné")).to_have_attribute("aria-pressed", "false")
    zone(page).click()
    page.keyboard.press("Control+a")
    page.keyboard.type("ligne sans style")
    assert styles(zone(page)) == [["ligne sans style", False, None, False]], styles(zone(page))
    button(page, "Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Ligne modifiée.")
    assert not fills(PINK), drawings()
    assert len(strokes()) == before, (before, strokes())
