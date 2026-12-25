"""B30: the bar does nothing on a word selected inside a passage (not at its start).

In the zone of "Modifier le paragraphe" on the mixed paragraph of the "rapport", a
double click on « paragraphe » of « Ce paragraphe mêle » selects that word, in the middle
of its passage. « Gras », « Souligné » or « Taille » (20) then split the passage around
the word, but changed neither the word nor anything else: the zone showed it as before and
« Valider » wrote it as before. A word at the start of a passage (« Ce ») was formatted.

Expected (recipe point 9): every control of the bar acts on the selection of the zone,
wherever it starts and ends: a word inside a passage, a word at the end of a passage, a
selection over three passages. The selected letters, and they only, take the formatting
asked, in the zone, in the passages « Valider » sends, and in the page read back by
/api/richtext/analyze; every other letter keeps its formatting. « Interligne » applies to
the block and keeps the selection for the next control.
"""

from __future__ import annotations

import json

import pytest

from fixtures import e07_pdfs

WORD_AT = """([needle, k]) => {
  const z = document.querySelector('.e07-zone');
  const w = document.createTreeWalker(z, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) { const i = n.data.indexOf(needle); if (i >= 0) {
    const r = document.createRange(); r.setStart(n, i + k); r.setEnd(n, i + k + 1);
    const b = r.getBoundingClientRect(); return {x: b.left + b.width / 2, y: b.top + b.height / 2}; } }
  return null;
}"""

# the selection of the zone in characters of its text, with what it holds
SELECTION = """() => { const z = document.querySelector('.e07-zone'); const s = getSelection();
  if (!s.rangeCount || !z.contains(s.anchorNode)) return null;
  const r = s.getRangeAt(0); const pre = document.createRange();
  pre.selectNodeContents(z); pre.setEnd(r.startContainer, r.startOffset);
  return {text: s.toString(), sameNode: r.startContainer === r.endContainer, startOffset: r.startOffset,
          start: pre.toString().length, end: pre.toString().length + s.toString().length}; }"""

# select [start, end) of the zone's text: the start in the node of its first letter
SELECT = """([start, end]) => {
  const z = document.querySelector('.e07-zone'); const nodes = []; let acc = 0;
  const w = document.createTreeWalker(z, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) { nodes.push([n, acc]); acc += n.data.length; }
  const startAt = (k) => { for (const [n, a] of nodes) if (k >= a && k < a + n.data.length) return [n, k - a]; };
  const endAt = (k) => { for (const [n, a] of nodes) if (k > a && k <= a + n.data.length) return [n, k - a]; };
  const s = startAt(start), e = endAt(end);
  getSelection().setBaseAndExtent(s[0], s[1], e[0], e[1]);
  return getSelection().toString();
}"""

# the formatting of every letter of the zone, as its passage holds it and as it is shown
LETTERS = """() => {
  const z = document.querySelector('.e07-zone'); const out = [];
  const w = document.createTreeWalker(z, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const p = n.parentNode, d = p.dataset || {}, cs = getComputedStyle(p);
    for (const c of n.data) out.push({c, font: d.font, size: Number(d.size), bold: d.bold === 'true',
      italic: d.italic === 'true', underline: d.underline === 'true', color: (d.color || '').toLowerCase(),
      shownBold: Number(cs.fontWeight) >= 600, shownItalic: cs.fontStyle !== 'normal',
      shownUnderline: cs.textDecorationLine.includes('underline'), shownColor: cs.color});
  }
  return out;
}"""

GREEN = "#00aa00"
# what each control changes, in the zone's passages and in the page read back
CHANGES = {
    "Gras": ("bold", None),
    "Italique": ("italic", None),
    "Souligné": ("underline", None),
    "Control+b": ("bold", None),
    "Taille": ("size", 16.0),
    "Taille 20": ("size", 20.0),
    "Police": ("font", "cour"),
    "Couleur": ("color", GREEN),
}
# a word inside a passage (double click, as the user does), a word ending its passage,
# a selection over three passages (end of the bold one, ", un ", start of the italic one)
WHERE = {
    "middle": None,
    "end": ("Ce paragraphe mêle", "mêle"),
    "three": ("un passage gras, un passage italique", "gras, un passage"),
}


def _open_mixed(page, ui):
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    b = next(x for x in a["blocks"] if x["type"] == "paragraphe"
             and any(s["bold"] for l in x["lines"] for s in l["spans"]))
    ui.command(page, "Modifier le paragraphe").click()
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    r = b["display_rect"]
    page.locator("#page-image").click(position={"x": (r[0] + r[2]) / 2 * s, "y": (r[1] + r[3]) / 2 * s})
    zone = page.locator(".e07-zone")
    zone.wait_for()
    return zone, b


def _select(page, where) -> tuple[int, int]:
    if WHERE[where] is None:
        p = page.evaluate(WORD_AT, ["paragraphe mêle", 3])
        page.mouse.dblclick(p["x"], p["y"])
        sel = page.evaluate(SELECTION)
        if not sel or sel["text"].strip() != "paragraphe" or not sel["sameNode"] or sel["startOffset"] <= 0:
            raise RuntimeError(f"precondition: the double click does not select a word inside its passage: {sel!r}")
        return sel["start"], sel["end"]  # the word, and the space after it Windows selects with it
    context, part = WHERE[where]
    text = page.evaluate("() => document.querySelector('.e07-zone').textContent")
    start = text.index(context) + context.index(part)
    got = page.evaluate(SELECT, [start, start + len(part)])
    if got != part:
        raise RuntimeError(f"precondition: the selection is {got!r}, not {part!r}")
    return start, start + len(part)


def _apply(page, control):
    bar = page.get_by_role("toolbar", name="Mise en forme du texte")
    if control.startswith("Taille"):
        bar.get_by_label("Taille").fill(f"{CHANGES[control][1]:g}")
    elif control == "Police":
        bar.get_by_label("Police").select_option(label="Courier")
    elif control == "Couleur":
        bar.get_by_label("Couleur", exact=True).fill(GREEN)
    elif control == "Control+b":
        page.keyboard.press("Control+b")
    else:
        bar.get_by_role("button", name=control, exact=True).click()
    page.wait_for_timeout(150)


def _wanted(letter, prop, value):
    if prop == "size":
        return abs(letter["size"] - value) < 0.01
    return letter[prop] == value


def _zone_errors(before, after, start, end, prop, value):
    """Every letter of the zone that does not hold what it should, as a list of messages."""
    errors = []
    if [x["c"] for x in after] != [x["c"] for x in before]:
        return [f"the text of the zone changed: {''.join(x['c'] for x in after)!r}"]
    for i, (old, new) in enumerate(zip(before, after)):
        keep = {k: v for k, v in old.items() if not k.startswith("shown") and k != "c"}
        got = {k: v for k, v in new.items() if not k.startswith("shown") and k != "c"}
        if start <= i < end:
            if not _wanted(new, prop, value):
                errors.append(f"selected letter {i} {new['c']!r} does not have {prop}={value}: {got}")
            keep.pop(prop)
            got.pop(prop)
        if keep != got:
            errors.append(f"letter {i} {new['c']!r} changed from {keep} to {got}")
        if (new["shownBold"], new["shownItalic"], new["shownUnderline"]) != (new["bold"], new["italic"],
                                                                             new["underline"]):
            errors.append(f"letter {i} {new['c']!r} is not shown as its passage holds it: {new}")
    return errors


def _page_letters(page, rect):
    """The letters (no space) of the block read back at the place of the mixed paragraph."""
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    block = next(x for x in a["blocks"] if abs(x["display_rect"][1] - rect[1]) < 3)
    out = []
    for line in block["lines"]:
        for sp in line["spans"]:
            for c in sp["text"]:
                if not c.isspace():
                    out.append({"c": c, "font": sp["font"], "size": sp["size"], "bold": sp["bold"],
                                "italic": sp["italic"], "color": sp["color"].lower()})
    return out


@pytest.mark.parametrize("control", list(CHANGES))
@pytest.mark.parametrize("where", list(WHERE))
def test_the_bar_formats_the_selected_letters_only(page, ui, where, control):
    zone, block = _open_mixed(page, ui)
    page_before = _page_letters(page, block["display_rect"])
    before = page.evaluate(LETTERS)
    if not before or before[0]["size"] != 11 or before[0]["bold"]:
        raise RuntimeError(f"precondition: the zone does not start with the regular 11 pt passage: {before[:1]!r}")
    start, end = _select(page, where)
    prop, value = CHANGES[control]
    if value is None:
        # a toggle gives the selection the opposite of what its button shows (the first letter's)
        name = {"bold": "Gras", "italic": "Italique", "underline": "Souligné"}[prop]
        pressed = page.locator(f".e07-bar button[aria-label='{name}']").get_attribute("aria-pressed")
        if pressed != str(before[start][prop]).lower():
            raise RuntimeError(f"precondition: « {name} » shows {pressed}, the first selected letter {before[start]}")
        value = pressed != "true"
    if prop == "font":
        value = page.evaluate("() => [...document.querySelector('.e07-bar select').options]"
                              ".find(o => o.textContent === 'Courier').value")

    _apply(page, control)
    errors = _zone_errors(before, page.evaluate(LETTERS), start, end, prop, value)
    assert not errors, "\n".join(errors[:12])
    if page.evaluate("() => document.querySelector('.e07-zone').contains(document.activeElement)"):
        sel = page.evaluate(SELECTION)
        assert sel and (sel["start"], sel["end"]) == (start, end), f"the selection did not stay on the same letters: {sel}"

    sent = []
    page.on("request", lambda r: sent.append(json.loads(r.post_data)) if r.url.endswith("/api/richtext/write") else None)
    page.get_by_role("button", name="Valider", exact=True).click()
    page.wait_for_function("() => !document.querySelector('.e07-zone') || document.querySelector('#messages .error')")
    refused = page.evaluate("() => document.querySelector('.e07-zone') && document.querySelector('#messages .error').textContent")
    if refused:
        raise RuntimeError(f"precondition: the server refuses the write: {refused}")
    # the passages sent hold, letter by letter, what the zone showed
    letters = [{"c": c, "font": p["font"], "size": p["size"], "bold": p["bold"], "italic": p["italic"],
                "underline": p["underline"], "color": p["color"].lower()}
               for p in sent[0]["passages"] for c in p["text"]]
    base = [{k: v for k, v in x.items() if not k.startswith("shown")} for x in before]
    shown = list(base)
    for i in range(start, end):
        shown[i] = {**shown[i], prop: value}
    for i, (want, got) in enumerate(zip(shown, letters)):
        if prop == "size" and start <= i < end:
            want = {**want, "size": got["size"]} if abs(got["size"] - value) < 0.01 else want
        assert want == got, f"letter {i} {got['c']!r} is sent as {got}, the zone showed {want}"
    assert len(letters) == len(shown), "the passages sent do not hold the text of the zone"

    # the page read back: the selected letters (spaces left out) have the formatting, the others kept theirs
    if prop == "underline":
        return  # /api/richtext/analyze does not read underlines: the passages sent prove it above
    after = _page_letters(page, block["display_rect"])
    assert [x["c"] for x in after] == [x["c"] for x in page_before], "the page does not read back the same letters"
    first = sum(1 for x in base[:start] if not x["c"].isspace())
    last = first + sum(1 for x in base[start:end] if not x["c"].isspace())
    for i, (old, new) in enumerate(zip(page_before, after)):
        if first <= i < last:
            if prop == "size":
                assert abs(new["size"] - value) < 0.1, f"read back letter {new['c']!r} at {new['size']} pt"
            elif prop == "font":
                assert new["font"] != old["font"] and "cour" in new["font"].lower(), f"read back {new}"
            else:
                assert new[prop] == value, f"read back letter {i} {new['c']!r} without {prop}={value}: {new}"
            # bold and italic are written by the variant of the font, whose name says them
            other = {prop, "font"} if prop in ("bold", "italic") else {prop}
            old, new = ({k: v for k, v in old.items() if k not in other},
                        {k: v for k, v in new.items() if k not in other})
        if "size" in old and "size" in new:
            assert abs(old.pop("size") - new.pop("size")) < 0.1, f"read back letter {i} {old['c']!r} changed size"
        assert old == new, f"read back letter {i} changed from {old} to {new}"


def test_line_height_keeps_the_word_selected_inside_a_passage(page, ui):
    zone, _block = _open_mixed(page, ui)
    before = page.evaluate(LETTERS)
    start, end = _select(page, "middle")
    bar = page.get_by_role("toolbar", name="Mise en forme du texte")
    bar.get_by_label("Interligne").fill("2")
    page.wait_for_timeout(150)
    assert zone.evaluate("e => e.style.lineHeight") == "2"
    assert page.evaluate(LETTERS) == before, "« Interligne » changed the letters or their passages"
    bar.get_by_role("button", name="Gras", exact=True).click()
    page.wait_for_timeout(150)
    errors = _zone_errors(before, page.evaluate(LETTERS), start, end, "bold", True)
    assert not errors, "\n".join(errors[:12])


def test_size_typed_key_by_key_stays_in_its_field(page, ui):
    """Each key typed in « Taille » reaches the selected word, and the next key the field, not the zone."""
    zone, _block = _open_mixed(page, ui)
    text = page.evaluate("() => document.querySelector('.e07-zone').textContent")
    start, end = _select(page, "middle")
    size = page.get_by_role("toolbar", name="Mise en forme du texte").get_by_label("Taille")
    size.click()
    size.press("Control+a")
    page.keyboard.type("18")
    page.wait_for_timeout(150)
    assert size.input_value() == "18"
    assert page.evaluate("() => document.querySelector('.e07-zone').textContent") == text
    letters = page.evaluate(LETTERS)
    assert {x["size"] for x in letters[start:end]} == {18}
    assert letters[0]["size"] == 11 and letters[end]["size"] == 11


def test_undo_and_redo_walk_back_through_the_bar_and_the_typing(page, ui):
    """Ctrl+Z after a control of the bar gives the formatting back, then the typing before it.

    The bar draws the zone again from its passages, which the browser's own history does
    not know: Ctrl+Z, and Ctrl+Y after it, walk the zone's history in the order of the gestures.
    """
    _open_mixed(page, ui)
    original = page.evaluate(LETTERS)
    page.keyboard.press("Control+Home")
    page.keyboard.type("XY ")
    typed = page.evaluate(LETTERS)
    if "".join(x["c"] for x in typed[:3]) != "XY ":
        raise RuntimeError("precondition: the typing did not reach the start of the zone")
    start, end = _select(page, "middle")
    page.get_by_role("toolbar", name="Mise en forme du texte").get_by_role("button", name="Gras", exact=True).click()
    page.wait_for_timeout(100)
    bold = page.evaluate(LETTERS)
    if not all(x["bold"] for x in bold[start:end]):
        raise RuntimeError("precondition: « Gras » did not reach the selected word")
    steps = []
    for key in ("Control+z", "Control+z", "Control+y", "Control+y"):
        page.keyboard.press(key)
        page.wait_for_timeout(100)
        steps.append(page.evaluate(LETTERS))
    assert steps[0] == typed, "Ctrl+Z after « Gras » did not give the word its formatting back"
    assert steps[1] == original, "the second Ctrl+Z did not take the typed text away"
    assert steps[2] == typed, "Ctrl+Y did not give the typed text back"
    assert steps[3] == bold, "the second Ctrl+Y did not give « Gras » back"
