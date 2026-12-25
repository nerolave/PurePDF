"""Step 27 from the page: a case of « Texte » is rich, word by word, and the format painter of step 24
serves it too, with one copy shared with « Corriger »; the icon and the cursor draw H1 (recette 27,
point 22).

Every test here fails on the code before the step (5527c78): the field of a case is a textarea of one
formatting, its panel has no painter, Ctrl+Maj+V in it does nothing, the icon is the round brush and
the hot spot of the cursor is (3, 20).
"""

from __future__ import annotations

import math
import re
import urllib.parse

from playwright.sync_api import expect

from app.engine import document
from fixtures import e03_pdfs, e24_pdfs

LABEL = "Reproduire la mise en forme (Ctrl+Maj+C, Ctrl+Maj+V)\u00a0; double clic pour l'appliquer plusieurs fois"
AREA = "Texte à ajouter"
CASE = ".e21-case"


# ---- helpers ----------------------------------------------------------------------------------

def open_doc(page, ui, data=None, name="e27.pdf", pages=3):
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)
    page.wait_for_function("document.getElementById('page-image').complete")


def bar(page):
    return page.get_by_role("toolbar", name="Mise en forme du texte")


def brush(page):
    return bar(page).get_by_role("group", name="Style").get_by_role("button", name=LABEL, exact=True)


def arm(page, ui):
    button = ui.command(page, "Texte")
    if button.get_attribute("aria-pressed") != "true":
        button.click()
    expect(button).to_have_attribute("aria-pressed", "true")


def click_at(page, fx, fy):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)


def lay(page, fx, fy, text):
    """With « Texte » armed: a click on the page lays a new case, `text` typed in its field."""
    before = page.locator(CASE).count()
    click_at(page, fx, fy)
    expect(page.locator(CASE)).to_have_count(before + 1)
    serial = page.locator(CASE).nth(before).get_attribute("data-case")
    case = page.locator(f'{CASE}[data-case="{serial}"]')
    field = case.get_by_role("textbox", name=AREA)
    expect(field).to_be_focused()
    field.press_sequentially(text)
    expect(field).to_have_text(text)
    return case


# the mark of an empty passage at the caret (ZWSP, richtext.js) is not text: passages() drops it
_SPANS = """(el) => [...el.querySelectorAll('[role=textbox] .e07-span')].map((s) => [s.textContent.split(String.fromCharCode(160)).join(' ')
  .split(String.fromCharCode(0x200b)).join(''),
  s.dataset.font, Number(s.dataset.size), s.dataset.bold === 'true', s.dataset.italic === 'true',
  s.dataset.underline === 'true', (s.dataset.color || '').toLowerCase()]).filter((p) => p[0] !== '')"""


def spans(case):
    """The passages shown in the field of `case`: [text, font, size, bold, italic, underline, colour]."""
    return case.evaluate(_SPANS)


_CHAR = """([el, frag, k]) => {
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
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


def click_char(page, root, frag, k=0):
    """A click on the letter k of the first text holding `frag` inside the element `root`."""
    handle = root.element_handle()
    p = page.evaluate(_CHAR, [handle, frag, k])
    if p is None:
        raise RuntimeError(f"no text {frag!r} in {root}")
    page.mouse.click(p["x"], p["y"])


def revision(page):
    return page.evaluate("Editor.state.doc.revision")


def objects(page):
    return page.evaluate("Editor.api('/api/textlayer/list', {json: {}}).then(d => d.objects)")


def pdf_spans(n):
    with document.locked() as doc:
        d = doc[n].get_text("dict")
    return [s for b in d["blocks"] for ln in b.get("lines", []) for s in ln["spans"]]


def centre_of(page, rect):
    img = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = img["width"] / width
    return img["x"] + (rect[0] + rect[2]) / 2 * s, img["y"] + (rect[1] + rect[3]) / 2 * s


# ---- 1: Gras on a selection, Valider, reopen: word by word ----------------------------------------

def test_bold_on_a_selection_then_valider_and_reopen_give_the_formatting_word_by_word(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Un mot gras")
    for _ in range(4):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    shown = spans(case)
    assert [(s[0], s[3]) for s in shown] == [("Un mot ", False), ("gras", True)], shown
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    # read back in the PDF: two passages, only « gras » bold
    written = {s["text"].strip(): s for s in pdf_spans(0) if s["text"].strip() in ("Un mot", "gras")}
    assert set(written) == {"Un mot", "gras"}, [s["text"] for s in pdf_spans(0)]
    assert written["gras"]["flags"] & 16 or "bold" in written["gras"]["font"].lower(), written["gras"]
    assert not (written["Un mot"]["flags"] & 16) and "bold" not in written["Un mot"]["font"].lower(), written["Un mot"]
    # reopened, the case gives back each passage with its formatting
    obj = next(o for o in objects(page) if o["settings"]["text"] == "Un mot gras")
    x, y = centre_of(page, obj["rect"])
    page.mouse.click(x, y)
    expect(page.locator(CASE)).to_have_count(1)
    again = spans(page.locator(CASE))
    assert again == shown, (again, shown)


# ---- 2: the painter of a case's panel, from one case to a word of another ----------------------------

def test_painter_of_a_case_copies_then_applies_to_a_word_of_another_case(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    first = lay(page, 0.2, 0.2, "Alpha fort")
    for _ in range(4):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    bar(page).get_by_role("button", name="Italique", exact=True).click()
    second = lay(page, 0.2, 0.5, "Beta mot final")
    rev = revision(page)
    # back to the first case, the caret in « fort », then the painter of its panel
    click_char(page, first.get_by_role("textbox", name=AREA), "fort", 1)
    expect(brush(page)).to_be_visible()
    expect(brush(page).locator("use")).to_have_attribute("href", "#i-brush")
    brush(page).click()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    # a click on a letter of « mot » in the other case gives the whole word the copy
    click_char(page, second.get_by_role("textbox", name=AREA), "mot", 1)
    got = spans(second)
    assert [(s[0], s[3], s[4]) for s in got] == [("Beta ", False, False), ("mot", True, True), (" final", False, False)], got
    # loaded for once: released; nothing written in the PDF
    expect(brush(page)).to_have_attribute("aria-pressed", "false")
    assert revision(page) == rev


# ---- 3: Ctrl+Maj+C in an open block, Ctrl+Maj+V in a case ----------------------------------------------

def test_ctrl_maj_c_in_an_open_block_then_ctrl_maj_v_in_a_case(page, ui):
    open_doc(page, ui, e24_pdfs.build(), "pinceau.pdf", pages=2)
    button = ui.command(page, "Modifier le paragraphe")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    blocks = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: 0}})")["blocks"]
    rect = next(b for b in blocks if b["text"].startswith("Une phrase"))["display_rect"]
    page.mouse.click(*centre_of(page, rect))
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    click_char(page, zone, "Important", 2)
    copied = page.evaluate("""() => { const s = [...document.querySelectorAll('.e07-zone .e07-span')]
      .find((x) => x.textContent.includes('Important')); return [Number(s.dataset.size), s.dataset.color]; }""")
    page.keyboard.press("Control+Shift+C")
    page.keyboard.press("Escape")
    expect(zone).to_have_count(0)
    arm(page, ui)
    case = lay(page, 0.3, 0.6, "un mot")
    page.keyboard.press("Control+Shift+V")
    got = spans(case)
    assert [s[0] for s in got] == ["un ", "mot"], got
    word = got[1]
    assert word[2] == copied[0] and word[3] is True and word[6] == copied[1].lower(), (word, copied)
    # the font of the document is not one of a case: the font of the list of the same name, told
    assert word[1] == "win:times.ttf", word
    expect(page.locator(".message").filter(has_text="n'est pas disponible pour un texte ajouté")).to_have_count(1)


# ---- 4: the symbol i-brush is H1 -------------------------------------------------------------------

H1 = [
    ["path", {"d": "M2.5 21l4.5-12 4.5 12M4.2 16.8h5.6"}],
    ["rect", {"x": "13.5", "y": "2.5", "width": "8", "height": "4", "rx": "1.1"}],
    ["path", {"d": "M15.5 6.5v1.6h4V6.5"}],
    ["rect", {"x": "16.6", "y": "8.1", "width": "1.8", "height": "6", "rx": ".9"}],
]
_SYMBOL = """() => [...document.getElementById('i-brush').children].map((e) =>
  [e.tagName.toLowerCase(), Object.fromEntries([...e.attributes].map((a) => [a.name, a.value]))])"""


def test_symbol_i_brush_draws_h1(page, ui):
    assert page.evaluate(_SYMBOL) == H1
    # 67 at step 27; 79 since the twelve icons of step 30 (recette 30, point 22, demand of the human of 2026-11-20);
    # 81 since i-select and i-zoom100 of step 33 (recette 33, points 1 and Z1);
    # 82 since i-twopages of step 36 (« Deux pages côte à côte », accord of the lead of 2026-11-28);
    # 83 since i-savecopy of step 52 (« Enregistrer une copie », accord of the lead of 2026-12-01); 82 again since 2026-12-10, the button left the bar (one menu « Enregistrer »)
    # 83 since i-unlock of step 68 (the open lock of « Protection »), added by app/static/javascript.js
    # 84 since i-present of step 81 (the command « Présentation » of « Pages »), added by app/static/presentation.js
    # 88 since the three signs of step 88 (« Annoter »)
    # 89 since i-swap of step 99-notes (a comment put in the other margin)
    assert page.evaluate("document.querySelectorAll('#icons symbol').length") == 89
    # the stroke of the set: 1.5, round ends, no fill
    style = page.evaluate("""() => { const u = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      u.setAttribute('class', 'ic'); document.body.appendChild(u); const s = getComputedStyle(u);
      const out = [s.strokeWidth, s.strokeLinecap, s.fill]; u.remove(); return out; }""")
    assert style == ["1.5px", "round", "none"], style


# ---- 5: the hot spot of the cursor is the foot of the A ---------------------------------------------------

_CURSOR = """(el) => getComputedStyle(el).cursor"""
# the cursor image drawn on a canvas twice as large: what lies outside its 24 pixels is cut
_DRAWN = """async (svg) => {
  const big = svg.replace("width='24' height='24' viewBox='0 0 24 24'", "width='48' height='48' viewBox='-12 -12 48 48'");
  const img = new Image();
  img.src = 'data:image/svg+xml,' + encodeURIComponent(big);
  await img.decode();
  const c = document.createElement('canvas');
  c.width = 48; c.height = 48;
  const g = c.getContext('2d');
  g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, 48, 48).data;
  let outside = 0, inside = 0;
  for (let y = 0; y < 48; y++) for (let x = 0; x < 48; x++) {
    if (d[(y * 48 + x) * 4 + 3] < 8) continue;
    if (x < 12 || x >= 36 || y < 12 || y >= 36) outside++; else inside++;
  }
  // the darkest pixel lowest at the left: the foot of the A
  return {outside, inside};
}"""


def _cursor_of(page, el):
    value = el.evaluate(_CURSOR)
    m = re.match(r'url\("data:image/svg\+xml,(.+?)"\) ([\d.]+) ([\d.]+), copy', value)
    assert m, value
    return urllib.parse.unquote(m.group(1)), float(m.group(2)), float(m.group(3))


def test_hot_spot_of_the_cursor_falls_on_the_foot_of_the_a(page, ui):
    open_doc(page, ui, e24_pdfs.build(), "pinceau.pdf", pages=2)
    button = ui.command(page, "Modifier le paragraphe")
    button.click()
    blocks = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: 0}})")["blocks"]
    rect = next(b for b in blocks if b["text"].startswith("Une phrase"))["display_rect"]
    page.mouse.click(*centre_of(page, rect))
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    click_char(page, zone, "Important", 2)
    brush(page).click()
    expect(zone).to_have_class(re.compile(r"\be24-loaded\b"))
    svg, hx, hy = _cursor_of(page, zone)
    assert math.hypot(hx - 2.5, hy - 21) < 1, (hx, hy)
    for el in H1:
        assert "<" + el[0] + " " in svg
    assert svg.count("M2.5 21l4.5-12 4.5 12M4.2 16.8h5.6") == 2, svg  # white edge under the black stroke
    assert "M20 4l" not in svg and "c-2.3" not in svg, svg  # nothing of the round brush
    drawn = page.evaluate(_DRAWN, svg)
    assert drawn["outside"] == 0 and drawn["inside"] > 50, drawn
    # the same cursor, the same hot spot, over the field of a case, at another zoom
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(zone).to_have_count(0)
    arm(page, ui)
    case = lay(page, 0.3, 0.6, "Texte")
    brush(page).click()
    field = case.get_by_role("textbox", name=AREA)
    expect(field).to_have_class(re.compile(r"\be24-loaded\b"))
    page.get_by_role("button", name="Zoom avant").click()
    assert _cursor_of(page, field) == (svg, hx, hy)
