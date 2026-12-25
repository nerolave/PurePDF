"""Step 24 from the page: the format painter of « Modifier la ligne » and « Modifier le
paragraphe » (task « Corriger »), the way the user drives it: open the PDF, choose the tool,
open a block, the brush button, a click on a word, a drag, a double click, Échap, Ctrl+Z,
Ctrl+Maj+C and Ctrl+Maj+V, « Valider », read back by /api/richtext/analyze, another block
of another page (recipe points 1 to 13, 15 and 16).

Before step 24 the panel has no brush button: every test here fails on it.
"""

from __future__ import annotations

import re

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e24_pdfs

LABEL = "Reproduire la mise en forme (Ctrl+Maj+C, Ctrl+Maj+V)\u00a0; double clic pour l'appliquer plusieurs fois"
WAITING = "Pinceau chargé\u00a0: ouvrez un bloc puis cliquez sur un mot"
BOLD = "page:TimesNewRomanPS-BoldMT"


# ---- helpers ----------------------------------------------------------------------------------

def open_doc(page, ui, name="pinceau.pdf", data=None, pages=2):
    ui.open_bytes(page, name, data or e24_pdfs.build())
    ui.wait_open(page, name, pages)
    page.wait_for_function("document.getElementById('page-image').complete")


def analysis(page, n):
    return page.evaluate("(n) => Editor.api('/api/richtext/analyze', {json: {page: n}})", n)


def block(page, n, start):
    return next(b for b in analysis(page, n)["blocks"] if b["text"].startswith(start))


def at(page, rect, fx=0.5, fy=0.5):
    box = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = box["width"] / width
    return {"x": (rect[0] + fx * (rect[2] - rect[0])) * s, "y": (rect[1] + fy * (rect[3] - rect[1])) * s}


def tool(page, ui, name):
    button = ui.command(page, name)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    return button


def open_block(page, n, start, line=None, modifiers=None):
    b = block(page, n, start)
    rect = b["lines"][line]["display_rect"] if line is not None else b["display_rect"]
    page.locator("#page-image").click(position=at(page, rect), modifiers=modifiers or [])
    expect(zone(page)).to_be_visible()
    return b


def goto(page, n):
    page.get_by_role("button", name=f"Page {n + 1}", exact=True).click()
    page.wait_for_function("(n) => Editor.state.page === n && document.getElementById('page-image').complete", arg=n)


def zone(page):
    return page.locator(".e07-zone")


def bar(page):
    return page.get_by_role("toolbar", name="Mise en forme du texte")


def brush(page):
    return bar(page).get_by_role("button", name=LABEL, exact=True)


def pill_hint(page):
    return page.locator("#tool-pill > span")


_CHAR = """([frag, k]) => {
  const z = document.querySelector('.e07-zone');
  const w = document.createTreeWalker(z, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const i = n.data.split(String.fromCharCode(160)).join(' ').indexOf(frag);
    if (i < 0) continue;
    const r = document.createRange();
    r.setStart(n, i + k);
    r.setEnd(n, i + k + 1);
    const b = r.getBoundingClientRect();
    return {x: b.left + b.width / 2, y: b.top + b.height / 2};
  }
  return null;
}"""


def char(page, frag, k=0):
    """Viewport point of the letter k of the first text of the zone holding frag."""
    p = page.evaluate(_CHAR, [frag, k])
    if p is None:
        raise RuntimeError(f"no text {frag!r} in the zone: {zone(page).inner_text()!r}")
    return p


def click_char(page, frag, k=0, clicks=1):
    p = char(page, frag, k)
    page.mouse.click(p["x"], p["y"], click_count=clicks)


def drag(page, a, b):
    # whole pixels: in headless Chromium a press at a fractional point of the zone starts no selection
    ax, ay, bx, by = (round(v) for v in (a["x"], a["y"], b["x"], b["y"]))
    page.mouse.move(ax, ay)
    page.mouse.down()
    page.mouse.move((ax + bx) // 2, (ay + by) // 2, steps=3)
    page.mouse.move(bx, by, steps=3)
    page.mouse.up()


_SPAN = """(frag) => {
  const sp = [...document.querySelectorAll('.e07-zone .e07-span')].find((s) => s.textContent.includes(frag));
  return sp ? {text: sp.textContent, font: sp.dataset.font, size: Number(sp.dataset.size), bold: sp.dataset.bold,
               italic: sp.dataset.italic, underline: sp.dataset.underline, color: sp.dataset.color} : null;
}"""


def span(page, frag):
    return page.evaluate(_SPAN, frag)


def passages(page):
    return page.evaluate("[...document.querySelectorAll('.e07-zone .e07-span')].map((s) => "
                         "[s.textContent, s.dataset.font, s.dataset.size, s.dataset.bold, s.dataset.italic, "
                         "s.dataset.underline, s.dataset.color])")


def revision(page):
    return page.evaluate("Editor.state.doc.revision")


def page_spans(page, n):
    return [s for b in analysis(page, n)["blocks"] for ln in b["lines"] for s in ln["spans"]]


def written(page, n, text):
    found = [s for s in page_spans(page, n) if text in s["text"]]
    assert found, (text, [s["text"] for s in page_spans(page, n)])
    return found[0]


def underlines(n):
    with document.locked() as doc:
        return [d["rect"] for d in doc[n].get_drawings() if d["rect"].height < 2 and d["rect"].width > 3]


def word_rect(n, word):
    with document.locked() as doc:
        return [pymupdf.Rect(w[:4]) for w in doc[n].get_text("words") if w[4].startswith(word)]


# ---- points 1 and 2: the button ------------------------------------------------------------------

def _contrast(a, b):
    def lum(c):
        r, g, bb = (int(x) / 255 for x in re.findall(r"\d+", c)[:3])
        f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(bb)
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


_LAYOUT = """() => {
  const body = document.querySelector('#panel-slot .e07-bar');
  const b = body.getBoundingClientRect();
  const out = [];
  const items = [...body.querySelectorAll('button, input, select, .dd, .stepper')]
    .filter((e) => e.getClientRects().length && getComputedStyle(e).opacity !== '0');
  for (const e of items) {
    const r = e.getBoundingClientRect();
    if (r.left < b.left - 0.5 || r.right > b.right + 0.5) out.push('outside: ' + (e.getAttribute('aria-label') || e.className));
    if (e.tagName === 'BUTTON' && e.scrollWidth > e.clientWidth + 1) out.push('cut: ' + e.getAttribute('aria-label'));
  }
  const style = [...body.querySelectorAll('.segb[aria-label="Style"] button')].map((e) => e.getBoundingClientRect());
  for (let i = 1; i < style.length; i++) if (style[i].left < style[i - 1].right - 0.5) out.push('overlap ' + i);
  for (const r of style) if (r.width < 28) out.push('narrow ' + r.width);
  return {out, scroll: body.scrollWidth - body.clientWidth};
}"""


def test_button_in_the_style_group_by_keyboard_in_both_themes_and_widths(page, ui):
    open_doc(page, ui)
    tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    b = brush(page)
    expect(b).to_be_visible()
    expect(b).to_have_attribute("title", LABEL)
    expect(b).to_have_attribute("aria-pressed", "false")
    expect(b.locator("use")).to_have_attribute("href", "#i-brush")
    expect(bar(page).get_by_role("group", name="Style").get_by_role("button", name=LABEL, exact=True)).to_have_count(1)
    # Tab from Souligné reaches it; Entrée and Espace act as a click
    bar(page).get_by_role("button", name="Souligné", exact=True).focus()
    page.keyboard.press("Tab")
    expect(b).to_be_focused()
    page.keyboard.press("Enter")
    expect(b).to_have_attribute("aria-pressed", "true")
    page.keyboard.press(" ")
    expect(b).to_have_attribute("aria-pressed", "false")
    expect(zone(page)).to_be_visible()
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
        for pressed in (False, True):
            if (b.get_attribute("aria-pressed") == "true") != pressed:
                b.click()
            stroke = b.locator("svg").evaluate("e => getComputedStyle(e).stroke")
            back = b.evaluate("e => { const c = getComputedStyle(e).backgroundColor;"
                              " return c === 'rgba(0, 0, 0, 0)' ? getComputedStyle(e.parentNode).backgroundColor : c; }")
            assert _contrast(stroke, back) >= 3, (theme, pressed, stroke, back)
    for size in ({"width": 1024, "height": 720}, {"width": 1440, "height": 900}):
        page.set_viewport_size(size)
        got = page.evaluate(_LAYOUT)
        assert got["out"] == [] and got["scroll"] <= 0, (size, got)


def test_no_button_in_texte_corriger_le_texte_nor_corriger_le_scan(page, ui):
    open_doc(page, ui)
    anywhere = page.get_by_role("button", name=LABEL, exact=True)
    tool(page, ui, "Corriger le texte")
    first = block(page, 0, "Une phrase")["lines"][0]["display_rect"]
    page.locator("#page-image").click(position=at(page, first, 0.12))
    expect(page.locator("#panel-slot")).to_contain_text("Corriger le texte")
    expect(anywhere).to_have_count(0)
    page.locator("#page-image").focus()
    page.keyboard.press("Escape")
    ui.command(page, "Corriger le scan").click()
    expect(anywhere).to_have_count(0)
    tool(page, ui, "Texte")
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.3, box["y"] + box["height"] * 0.6)
    expect(page.locator(".e03-text")).to_be_visible()
    expect(page.get_by_role("toolbar", name="Mise en forme du texte")).to_be_visible()
    # step 27 (recette 27, point 9): a case of « Texte » now has the painter, once, in its group Style
    # after Souligné; « Corriger le texte » and « Corriger le scan » still have none (above)
    style = page.get_by_role("toolbar", name="Mise en forme du texte").get_by_role("group", name="Style")
    expect(anywhere).to_have_count(1)
    expect(style.get_by_role("button", name=LABEL, exact=True)).to_have_count(1)
    expect(style.get_by_role("button").last).to_have_accessible_name(LABEL)


# ---- points 3, 4, 6, 8, 9: copy and apply in one block --------------------------------------------

def test_click_copies_then_a_click_on_a_word_applies_once_undo_redo_and_cancel(page, ui):
    open_doc(page, ui)
    before = revision(page)
    tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    # the user underlines « Important » (double click, Ctrl+U), then puts the caret inside it
    click_char(page, "Important", 3, clicks=2)
    page.keyboard.press("Control+u")
    assert span(page, "Important")["underline"] == "true"
    click_char(page, "Important", 3)
    b = brush(page)
    b.click()
    expect(b).to_have_attribute("aria-pressed", "true")
    expect(zone(page)).to_have_class(re.compile(r"\be24-loaded\b"))
    assert "url(" in zone(page).evaluate("e => getComputedStyle(e).cursor")
    # a space: nothing applied, still loaded
    shown = passages(page)
    click_char(page, " et un mot ", 0)
    assert passages(page) == shown
    expect(b).to_have_attribute("aria-pressed", "true")
    # a word: the whole word takes the characters part; loaded once, the painter is released
    click_char(page, "penché", 2)
    got = span(page, "penché")
    assert got == {"text": "penché", "font": BOLD, "size": 14, "bold": "true", "italic": "false",
                   "underline": "true", "color": "#cc1a1a"}, got
    expect(b).to_have_attribute("aria-pressed", "false")
    expect(zone(page)).not_to_have_class(re.compile(r"\be24-loaded\b"))
    assert "url(" not in zone(page).evaluate("e => getComputedStyle(e).cursor")
    # the controls show the formatting at the caret
    t = bar(page)
    expect(t.get_by_label("Police")).to_have_value(BOLD)
    expect(t.get_by_label("Taille")).to_have_value("14")
    expect(t.get_by_label("Couleur", exact=True)).to_have_value("#cc1a1a")
    expect(t.get_by_role("button", name="Gras", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(t.get_by_role("button", name="Italique", exact=True)).to_have_attribute("aria-pressed", "false")
    expect(t.get_by_role("button", name="Souligné", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(t.get_by_role("button", name="Aligner à gauche")).to_have_attribute("aria-pressed", "true")
    expect(t.get_by_label("Interligne")).to_have_value("1.2")
    applied = passages(page)
    # Ctrl+Z undoes the application alone, Ctrl+Y does it again
    page.keyboard.press("Control+z")
    assert span(page, "penché")["italic"] == "true" and span(page, "penché")["font"] == "page:TimesNewRomanPS-ItalicMT"
    assert span(page, "Important")["underline"] == "true"
    page.keyboard.press("Control+y")
    assert passages(page) == applied
    # Échap without the painter closes the block, the PDF unchanged
    page.keyboard.press("Escape")
    expect(zone(page)).to_have_count(0)
    assert revision(page) == before
    expect(page.locator("#doc-modified")).to_be_hidden()


# ---- points 5, 6, 7, 9, 10, 11, 12: kept, another page, a drag, Échap, Valider -----------------------

def test_double_click_keeps_it_across_annuler_and_another_page_then_valider_writes_it(page, ui):
    open_doc(page, ui)
    tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    click_char(page, "Important", 3, clicks=2)
    page.keyboard.press("Control+u")
    click_char(page, "Important", 3)
    b = brush(page)
    b.dblclick()
    expect(b).to_have_attribute("aria-pressed", "true")
    bar(page).get_by_role("button", name="Annuler", exact=True).click()
    expect(zone(page)).to_have_count(0)
    expect(pill_hint(page)).to_have_text(WAITING)
    goto(page, 1)
    expect(pill_hint(page)).to_have_text(WAITING)
    # the click that opens the block applies nothing
    target = open_block(page, 1, "Le paragraphe cible", line=0)
    assert all(p[1] == "page:ArialMT" and p[6] == "#000000" for p in passages(page)), passages(page)
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    expect(pill_hint(page)).not_to_have_text(WAITING)
    assert target["align"] == "centre"
    expect(bar(page).get_by_role("button", name="Centrer")).to_have_attribute("aria-pressed", "true")
    # a click on a word: its characters, and the paragraph part to the block
    click_char(page, "cible", 2)
    assert span(page, "cible") == {"text": "cible", "font": BOLD, "size": 14, "bold": "true", "italic": "false",
                                   "underline": "true", "color": "#cc1a1a"}
    expect(bar(page).get_by_role("button", name="Aligner à gauche")).to_have_attribute("aria-pressed", "true")
    expect(bar(page).get_by_label("Interligne")).to_have_value("1.2")
    assert zone(page).evaluate("e => [e.style.textAlign, e.style.lineHeight]") == ["left", "1.2"]
    # kept: a drag over two passages of different styles applies to those letters only
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    drag(page, char(page, "paragraphe", 3), char(page, "cible", 2))
    assert span(page, "agraphe")["text"] == "agraphe cible"
    assert span(page, "Le par")["text"] == "Le par" and span(page, "Le par")["font"] == "page:ArialMT"
    assert span(page, "agraphe")["font"] == BOLD
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    # Échap releases the painter, the block and its text stay
    page.keyboard.press("Escape")
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    expect(zone(page)).to_be_visible()
    assert span(page, "agraphe")["text"] == "agraphe cible"
    before = revision(page)
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(zone(page)).to_have_count(0)
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=before)
    expect(page.locator(".message.error")).to_have_count(0)
    # read back by the analysis: the passage carries the font of page 1, its size, colour and bold
    got = written(page, 1, "agraphe")
    assert (got["font"], got["size"], got["bold"], got["italic"], got["color"]) == (
        "TimesNewRomanPS-BoldMT", 14.0, True, False, "#cc1a1a"), got
    assert written(page, 1, "Le par")["font"] == "ArialMT"
    assert written(page, 1, "de la page deux")["font"] == "ArialMT"
    again = block(page, 1, "Le par")
    assert again["align"] == "gauche" and abs(again["line_height"] - 1.2) < 0.06, again
    # underlined: one line under « agraphe cible »
    lines = underlines(1)
    assert len(lines) == 1, lines
    first, second = word_rect(1, "paragraphe")[0], word_rect(1, "cible")[0]
    assert first.x0 + 1 < lines[0].x0 < first.x1 and abs(lines[0].x1 - second.x1) < 1.5, (lines, first, second)
    assert second.y1 - 4 < lines[0].y0 < second.y1 + 3, (lines, second)
    # the other page is unchanged
    assert [s["font"] for s in page_spans(page, 0)][:2] == ["TimesNewRomanPSMT", "TimesNewRomanPS-BoldMT"]


# ---- points 6, 7, 11, 13: the other mode, the replacement font, Échap at the pill ---------------------

def test_kept_in_the_other_mode_replacement_reported_and_echap_at_the_pill(page, ui):
    open_doc(page, ui)
    tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    click_char(page, "penché", 2)
    brush(page).dblclick()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    before = revision(page)
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(zone(page)).to_have_count(0)
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=before)
    expect(pill_hint(page)).to_have_text(WAITING)
    line_tool = tool(page, ui, "Modifier la ligne")
    expect(pill_hint(page)).to_have_text(WAITING)
    goto(page, 1)
    open_block(page, 1, "Le paragraphe cible", line=0)
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    click_char(page, "cible", 1)
    assert span(page, "cible")["font"] == "page:TimesNewRomanPS-ItalicMT"
    # the word made bold too: bold italic Times is in no page of the document
    click_char(page, "cible", 1, clicks=2)
    page.keyboard.press("Control+b")
    assert span(page, "cible")["bold"] == "true" and span(page, "cible")["italic"] == "true"
    before = revision(page)
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(zone(page)).to_have_count(0)
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=before)
    warning = page.locator(".message.warning").filter(has_text="TimesNewRomanPS-ItalicMT")
    expect(warning).to_have_count(1)
    expect(warning).to_contain_text("de Windows la remplace.")
    expect(page.locator(".message.error")).to_have_count(0)
    got = written(page, 1, "cible")
    assert got["bold"] and got["italic"], got
    # still loaded (kept): Échap at the pill releases it, the tool stays; a second Échap leaves the tool
    expect(pill_hint(page)).to_have_text(WAITING)
    page.locator("#page-image").focus()
    page.keyboard.press("Escape")
    expect(pill_hint(page)).to_have_text("Maj+clic ajoute la ligne suivante")
    expect(line_tool).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Escape")
    expect(line_tool).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#tool-pill")).to_be_hidden()


def test_echap_twice_then_a_drag_over_a_line_break_between_two_blocks(page, ui):
    open_doc(page, ui)
    tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    click_char(page, "bleu", 1)
    # loaded, Échap releases only; not loaded, Échap closes the block
    brush(page).click()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Escape")
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    expect(zone(page)).to_be_visible()
    page.keyboard.press("Escape")
    expect(zone(page)).to_have_count(0)
    # loaded for once, it survives Annuler; Maj+clic adds the next block after a line break
    open_block(page, 0, "Une phrase")
    click_char(page, "bleu", 1)
    brush(page).click()
    bar(page).get_by_role("button", name="Annuler", exact=True).click()
    expect(pill_hint(page)).to_have_text(WAITING)
    goto(page, 1)
    open_block(page, 1, "Le paragraphe cible")
    open_block(page, 1, "Un second", modifiers=["Shift"])
    expect(zone(page).locator("br")).to_have_count(1)
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    drag(page, char(page, "mot par mot.", 9), char(page, "Un second", 4))
    assert span(page, "ot.")["text"] == "ot." and span(page, "ot.")["color"] == "#1a33b3"
    # the release falls on « e » of « second »: the letters up to it, after the line break
    after = span(page, "Un s")
    assert after["text"] in ("Un s", "Un se") and after["font"] == "page:TimesNewRomanPSMT", after
    assert span(page, "cond")["font"] == "page:ArialMT"
    assert span(page, "mot par m")["font"] == "page:ArialMT"
    expect(brush(page)).to_have_attribute("aria-pressed", "false")


# ---- points 4, 15, 16: words, the shortcuts, outside the block, another document ----------------------

# every Ctrl+Maj key event, taken first of all (window, capture); read after its dispatch
_KEYS = """() => { window.__events = [];
  window.addEventListener('keydown', (e) => { if (e.ctrlKey && e.shiftKey && e.key.length === 1) window.__events.push(e); }, true);
}"""
_READ = "window.__events.map((e) => [e.key, e.defaultPrevented])"


def test_shortcuts_words_with_apostrophe_and_hyphen_and_another_document(page, ui):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate(_KEYS)
    open_doc(page, ui)
    tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    page.evaluate("navigator.clipboard.writeText('INTRUS')")
    # no copy yet: Ctrl+Maj+V does nothing, and never pastes
    click_char(page, "phrase", 2)
    shown = passages(page)
    page.keyboard.press("Control+Shift+V")
    assert passages(page) == shown
    assert "INTRUS" not in zone(page).inner_text()
    # a selection over two styles: the first letter's formatting is copied
    drag(page, char(page, "un mot ", 4), char(page, "Important", 4))
    brush(page).click()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    click_char(page, "bleu", 1)
    assert span(page, "bleu")["color"] == "#000000" and span(page, "bleu")["font"] == "page:TimesNewRomanPSMT"
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    # Ctrl+Maj+C copies without loading the painter
    click_char(page, "Important", 2)
    page.keyboard.press("Control+Shift+C")
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    assert page.evaluate(_READ).count(["C", True]) == 1
    page.keyboard.press("Escape")
    expect(zone(page)).to_have_count(0)
    # outside a block the keys keep their behaviour (not prevented)
    page.locator("#page-image").focus()
    page.keyboard.press("Control+Shift+V")
    assert page.evaluate(_READ).pop() == ["V", False]
    # the copy is kept for another block: Ctrl+Maj+V at the caret gives the whole word
    open_block(page, 0, "Un autre")
    click_char(page, "aujourd", 3)
    page.keyboard.press("Control+Shift+V")
    assert span(page, "aujourd")["text"] == "d'aujourd'hui" and span(page, "aujourd")["font"] == BOLD
    assert "INTRUS" not in zone(page).inner_text()
    # in a field of the panel, Ctrl+Maj+V is not taken
    bar(page).get_by_label("Taille").focus()
    page.keyboard.press("Control+Shift+V")
    assert page.evaluate(_READ).pop() == ["V", False]
    # the button, then a click on a part of « porte-plume »: the whole word
    click_char(page, "aujourd", 2)
    brush(page).click()
    click_char(page, "plume", 2)
    assert span(page, "plume")["text"] == "porte-plume" and span(page, "plume")["font"] == BOLD
    page.keyboard.press("Escape")
    page.once("dialog", lambda d: d.accept())
    # another document: the copy is forgotten
    open_doc(page, ui, "autre.pdf", e24_pdfs.other_document(), pages=1)
    if ui.command(page, "Modifier le paragraphe").get_attribute("aria-pressed") != "true":
        tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Un texte")
    click_char(page, "texte", 2)
    shown = passages(page)
    page.keyboard.press("Control+Shift+V")
    assert passages(page) == shown
    expect(brush(page)).to_have_attribute("aria-pressed", "false")


# ---- point 6: Quitter, another tool, another task release it ------------------------------------------

def _load_kept_then_cancel(page):
    click_char(page, "Important", 2)
    brush(page).dblclick()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    bar(page).get_by_role("button", name="Annuler", exact=True).click()
    expect(pill_hint(page)).to_have_text(WAITING)


def test_quitter_another_tool_and_another_task_release_it(page, ui):
    open_doc(page, ui)
    para = tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    _load_kept_then_cancel(page)
    page.locator("#tool-pill").get_by_role("button", name="Quitter", exact=True).click()
    expect(para).to_have_attribute("aria-pressed", "false")
    tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    _load_kept_then_cancel(page)
    tool(page, ui, "Corriger le texte")
    tool(page, ui, "Modifier le paragraphe")
    expect(pill_hint(page)).not_to_have_text(WAITING)
    open_block(page, 0, "Une phrase")
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    _load_kept_then_cancel(page)
    ui.open_task(page, "Pages")
    ui.open_task(page, "Corriger")
    if para.get_attribute("aria-pressed") != "true":
        tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
