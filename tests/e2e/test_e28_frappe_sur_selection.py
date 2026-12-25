"""Step 28, B10: a text typed over a selection takes the formatting of the first letter replaced, as in Word
(recette 28, points 6 to 9).

In the field of a case of « Texte » (new or reopened) and in an open block of « Modifier la ligne » and
« Modifier le paragraphe », a selection is given a formatting (Police, Taille, Couleur, Gras, Italique,
Souligné, by the panel or a shortcut), or already holds several, then a text replaces it: typed, composed
by a dead key (« ê »), or pasted (plain text, its invisible marks left out). Every test reads the zone, then
the PDF after « Valider » (``page.get_text("dict")``; underline read as the drawings under the word, as in
steps 24 and 27), and a case once more when reopened. Ctrl+Z once gives back the letters replaced with
their formatting, in the case or the block alone; Ctrl+Y types them again.

Every test here fails on the code before the step (eb945c1): the letters typed over a selection took the
formatting of the passage before it (the deleted start lost), and the second letter typed was a step of
the history of its own.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e24_pdfs
from test_e24_pinceau_page import block, open_block, tool, underlines, word_rect, zone
from test_e24_pinceau_page import open_doc as open_pinceau
from test_e27_pinceau_texte import AREA, CASE, arm, bar, centre_of, lay, objects, open_doc, pdf_spans, revision, spans

# ---- helpers ----------------------------------------------------------------------------------

# focus `el`, then select `length` characters from the first place of its text holding `needle`
_SELECT = """([el, needle, length]) => {
  el.focus();
  const nodes = []; let acc = 0;
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) { nodes.push([n, acc]); acc += n.data.length; }
  const full = nodes.map((x) => x[0].data).join('').split(String.fromCharCode(160)).join(' ');
  const at = full.indexOf(needle);
  if (at < 0) return null;
  const startAt = (k) => { for (const [n, a] of nodes) if (k >= a && k < a + n.data.length) return [n, k - a]; };
  const endAt = (k) => { for (const [n, a] of nodes) if (k > a && k <= a + n.data.length) return [n, k - a]; };
  const s = startAt(at), e = endAt(at + length);
  getSelection().setBaseAndExtent(s[0], s[1], e[0], e[1]);
  return getSelection().toString().split(String.fromCharCode(160)).join(' ');
}"""


def select(page, root, needle, length=None):
    length = len(needle) if length is None else length
    got = page.evaluate(_SELECT, [root.element_handle(), needle, length])
    full = page.evaluate("(e) => e.textContent.split(String.fromCharCode(160)).join(' ')", root.element_handle())
    if got is None or got != full[full.index(needle):full.index(needle) + length]:
        raise RuntimeError(f"precondition: the selection is not the one wanted: {got!r} in {full!r}")


def field(case):
    return case.get_by_role("textbox", name=AREA)


def set_colour(page, value):
    bar(page).get_by_label("Couleur", exact=True).evaluate(
        "(e, v) => { e.value = v; e.dispatchEvent(new Event('input', {bubbles: true}));"
        " e.dispatchEvent(new Event('change', {bubbles: true})); }", value)


_ZONE_SPANS = """() => [...document.querySelectorAll('.e07-zone .e07-span')].map((s) => [
  s.textContent.split(String.fromCharCode(160)).join(' ').split(String.fromCharCode(0x200b)).join(''),
  s.dataset.font, Number(s.dataset.size), s.dataset.bold === 'true', s.dataset.italic === 'true',
  s.dataset.underline === 'true', (s.dataset.color || '').toLowerCase()]).filter((p) => p[0] !== '')"""


def zone_spans(page):
    """The passages of the open block: [text, font, size, bold, italic, underline, colour]."""
    return page.evaluate(_ZONE_SPANS)


def holding(shown, text):
    found = [s for s in shown if text in s[0]]
    assert found, (text, shown)
    return found[0]


def rgb(value):
    if isinstance(value, int):
        return ((value >> 16) & 255, (value >> 8) & 255, value & 255)
    v = value.lstrip("#")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def near(a, b, tol=3):
    return all(abs(x - y) <= tol for x, y in zip(rgb(a), rgb(b)))


def written(n, text):
    """The span of the PDF page n holding `text`, read by page.get_text("dict")."""
    found = [s for s in pdf_spans(n) if text in s["text"]]
    assert found, (text, [s["text"] for s in pdf_spans(n)])
    return found[0]


def is_bold(s):
    return bool(s["flags"] & 16) or "bold" in s["font"].lower()


def is_italic(s):
    return bool(s["flags"] & 2) or "italic" in s["font"].lower() or "oblique" in s["font"].lower()


def underlined(n, word):
    rects = word_rect(n, word)
    assert rects, (word, "not on the page")
    r = rects[0]
    return any(u.x0 < r.x1 and u.x1 > r.x0 and r.y1 - 4 <= u.y0 <= r.y1 + 4 for u in underlines(n))


def validate_case(page):
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(0)
    expect(page.locator(".message.success").last).to_be_visible()


def reopen(page, text):
    obj = next(o for o in objects(page) if o["settings"]["text"] == text)
    page.mouse.click(*centre_of(page, obj["rect"]))
    expect(page.locator(CASE)).to_have_count(1)
    return page.locator(CASE)


def validate_block(page):
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(zone(page)).to_have_count(0)
    expect(page.locator(".message.success").last).to_be_visible()


# ---- point 6: a new case, Police, Taille, Couleur, Italique and Souligné set on the selection --------

def test_case_typing_over_a_selection_just_formatted_takes_its_formatting_then_pdf_and_reopen(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "abc def")
    for _ in range(3):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_label("Police").select_option("tiro")
    bar(page).get_by_label("Taille").fill("20")
    set_colour(page, "#cc0000")
    bar(page).get_by_role("button", name="Italique", exact=True).click()
    bar(page).get_by_role("button", name="Souligné", exact=True).click()
    done = holding(spans(case), "def")
    if done[1:] != ["tiro", 20.0, False, True, True, "#cc0000"]:
        raise RuntimeError(f"precondition: the selection is not formatted: {spans(case)}")
    select(page, field(case), "def")  # the same letters selected again, the focus back in the field
    page.keyboard.type("XY")
    shown = spans(case)
    assert [s[0] for s in shown] == ["abc ", "XY"], shown
    assert holding(shown, "XY")[1:] == ["tiro", 20.0, False, True, True, "#cc0000"], shown
    validate_case(page)
    xy = written(0, "XY")
    assert "times" in xy["font"].lower() and abs(xy["size"] - 20) < 0.1, xy
    assert near(xy["color"], "#cc0000") and is_italic(xy) and not is_bold(xy), xy
    assert underlined(0, "XY"), "« XY » is not underlined in the PDF"
    assert spans(reopen(page, "abc XY")) == shown


# ---- points 6, 8 and 9: a reopened case, a selection of two formattings, Ctrl+Z then Ctrl+Y ----------

def test_reopened_case_mixed_selection_takes_its_first_letter_then_one_undo_and_redo(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Un mot gras fin")
    select(page, field(case), "gras")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    validate_case(page)
    case = reopen(page, "Un mot gras fin")
    before = spans(case)
    if [(s[0], s[3]) for s in before] != [("Un mot ", False), ("gras", True), (" fin", False)]:
        raise RuntimeError(f"precondition: the reopened case is not the one written: {before}")
    rev = revision(page)
    select(page, field(case), "gras fin")  # starts in the bold passage, ends in the regular one
    page.keyboard.type("XY")
    shown = spans(case)
    assert [(s[0], s[3]) for s in shown] == [("Un mot ", False), ("XY", True)], shown
    # one Ctrl+Z gives back the letters replaced with their formatting, in the case alone
    field(case).press("Control+z")
    assert spans(case) == before, spans(case)
    assert revision(page) == rev
    field(case).press("Control+y")
    assert spans(case) == shown, spans(case)
    validate_case(page)
    xy = written(0, "XY")
    assert is_bold(xy), xy
    assert not is_bold(written(0, "Un mot")), written(0, "Un mot")
    assert spans(reopen(page, "Un mot XY")) == shown


# ---- point 8: a paste over a selection, plain text without its invisible marks ---------------------

def test_case_paste_over_a_selection_takes_its_first_letter_without_invisible_marks(page, ui):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "abc def")
    for _ in range(3):
        page.keyboard.press("Shift+ArrowLeft")
    set_colour(page, "#00aa00")
    bar(page).get_by_label("Taille").fill("18")
    select(page, field(case), "def")
    page.evaluate("navigator.clipboard.writeText('P' + String.fromCharCode(0x200b) + 'Q' + String.fromCharCode(0x200f) + 'R')")
    field(case).press("Control+v")
    shown = spans(case)
    assert [s[0] for s in shown] == ["abc ", "PQR"], shown
    assert holding(shown, "PQR")[2] == 18.0 and holding(shown, "PQR")[6] == "#00aa00", shown
    assert not case.evaluate("(e) => e.querySelector('[role=textbox]').querySelector(':not(.e07-span):not(br)')")
    validate_case(page)
    pqr = written(0, "PQR")
    assert abs(pqr["size"] - 18) < 0.1 and near(pqr["color"], "#00aa00"), pqr
    assert "​" not in pqr["text"] and "‏" not in pqr["text"], ascii(pqr["text"])


# ---- point 8: « ê » by a dead key over a selection made bold by Ctrl+G --------------------------------

def test_case_dead_key_over_a_selection_set_bold_by_ctrl_g(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "abc def")
    for _ in range(3):
        page.keyboard.press("Shift+ArrowLeft")
    page.keyboard.press("Control+g")
    if [(s[0], s[3]) for s in spans(case)] != [("abc ", False), ("def", True)]:
        raise RuntimeError(f"precondition: Ctrl+G did not make the selection bold: {spans(case)}")
    select(page, field(case), "def")
    cdp = page.context.new_cdp_session(page)
    cdp.send("Input.imeSetComposition", {"text": "^", "selectionStart": 1, "selectionEnd": 1})
    page.wait_for_timeout(100)
    cdp.send("Input.insertText", {"text": "ê"})
    page.wait_for_timeout(200)
    shown = spans(case)
    assert [(s[0], s[3]) for s in shown] == [("abc ", False), ("ê", True)], shown
    assert field(case).evaluate("(e) => e.textContent.includes(String.fromCharCode(0x200b))") is False, \
        "the mark of the composition stayed in the field"
    validate_case(page)
    assert is_bold(written(0, "ê")), written(0, "ê")
    assert not is_bold(written(0, "abc")), written(0, "abc")


# ---- points 7 and 9: « Modifier la ligne », a selection starting a bold red passage --------------------

def test_line_block_typing_over_a_selection_starting_a_passage_then_one_undo_and_redo(page, ui):
    open_pinceau(page, ui, "pinceau.pdf", e24_pdfs.build(), pages=2)
    tool(page, ui, "Modifier la ligne")
    open_block(page, 0, "Une phrase", line=0)
    important = holding(zone_spans(page), "Important")
    rev = revision(page)
    before = zone_spans(page)
    select(page, zone(page), "Important puis")  # from the bold red 14 points into the regular passage
    page.keyboard.type("XY")
    shown = zone_spans(page)
    assert holding(shown, "XY")[1:] == important[1:], (shown, important)
    assert "Une phrase avec un mot XY un mot" in "".join(s[0] for s in shown), shown
    page.keyboard.press("Control+z")
    assert zone_spans(page) == before, zone_spans(page)
    assert revision(page) == rev
    page.keyboard.press("Control+y")
    assert zone_spans(page) == shown, zone_spans(page)
    validate_block(page)
    xy = written(0, "XY")
    assert is_bold(xy) and abs(xy["size"] - 14) < 0.2 and near(xy["color"], important[6]), xy
    assert not is_bold(written(0, "Une phrase")), written(0, "Une phrase")


# ---- point 7: « Modifier le paragraphe », Ctrl+I and Ctrl+U set on a blue word, then typing ------------

def test_paragraph_block_typing_over_a_selection_just_set_italic_and_underlined(page, ui):
    open_pinceau(page, ui, "pinceau.pdf", e24_pdfs.build(), pages=2)
    tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    select(page, zone(page), "bleu")
    page.keyboard.press("Control+i")
    page.keyboard.press("Control+u")
    blue = holding(zone_spans(page), "bleu")
    if not (blue[4] and blue[5]) or near(blue[6], "#000000"):
        raise RuntimeError(f"precondition: « bleu » is not blue, italic and underlined: {blue}")
    select(page, zone(page), "bleu")
    page.keyboard.type("ZZ")
    shown = zone_spans(page)
    assert holding(shown, "ZZ")[1:] == blue[1:], (shown, blue)
    validate_block(page)
    zz = written(0, "ZZ")
    assert is_italic(zz) and near(zz["color"], blue[6]), zz
    assert underlined(0, "ZZ"), "« ZZ » is not underlined in the PDF"
    assert not is_italic(written(0, "sur la page")), written(0, "sur la page")
