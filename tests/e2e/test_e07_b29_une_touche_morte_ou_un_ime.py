"""B29: a composed letter typed over a selection that spans passages is written with its dead key: « ^ê ».

An IME in several steps (k, か, かん, かんじ, 漢字) over the same selection left « k漢字 ».

In the zone of "Modifier le paragraphe" on the mixed paragraph of the "rapport", a
selection that starts a passage and ends in another one (from the first letter of the
bold passage into the italic one, from the first letter of the italic passage into the
regular one after it, or the whole zone by Ctrl+A) is replaced by a letter typed through
a composition, as a dead key gives it (« ^ » then « e » for « ê ») or an IME: the
composition is played through Chromium's protocol (Input.imeSetComposition with « ^ »,
then Input.insertText with « ê », which commits it). The zone keeps the « ^ » of the
dead key before the letter (« ^ê »), and « Valider » writes « ^ê » into the PDF.

Expected: the composed letter appears once, in place of the selection, the caret right
after it, and the dead key leaves nothing (the text typed is the text written, recipe
points 8 and 12): the zone holds the old text with the selection replaced by « ê », and
the page read back after « Valider » has no « ^ ».
"""

from __future__ import annotations

import json
import re

import pytest

from fixtures import e07_pdfs

# a selection given by the text it starts with and its length, in the zone's text
SELECTIONS = {
    "bold_start_into_italic": ("un passage gras, un passage italique", 24),
    "italic_start_into_regular": ("passage italique et", 19),
    "whole_zone": None,  # Ctrl+A
}

ZONE_TEXT = "() => document.querySelector('.e07-zone').textContent.split('\\u200b').join('')"

SELECT = """([needle, length]) => {
    const z = document.querySelector('.e07-zone');
    const nodes = []; let acc = 0;
    const w = document.createTreeWalker(z, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) { nodes.push([n, acc]); acc += n.data.length; }
    const full = nodes.map(x => x[0].data).join('');
    const at = full.indexOf(needle);
    if (at < 0) return null;
    // the start inside the node that holds the first letter, the end inside the one before it
    const startAt = (k) => { for (const [n, a] of nodes) if (k >= a && k < a + n.data.length) return [n, k - a]; };
    const endAt = (k) => { for (const [n, a] of nodes) if (k > a && k <= a + n.data.length) return [n, k - a]; };
    const s = startAt(at), e = endAt(at + length);
    getSelection().setBaseAndExtent(s[0], s[1], e[0], e[1]);
    return {start: at, end: at + length, text: getSelection().toString(),
            startsPassage: s[1] === 0 && s[0].parentNode.classList.contains('e07-span')};
}"""

BEFORE_CARET = """() => {
    const z = document.querySelector('.e07-zone'); const sel = getSelection();
    if (!sel.rangeCount || !z.contains(sel.anchorNode) || !sel.isCollapsed) return null;
    const r = document.createRange(); r.selectNodeContents(z); r.setEnd(sel.anchorNode, sel.anchorOffset);
    return r.toString().split('\\u200b').join('');
}"""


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
    zone.click()
    return zone


def _page_text(page) -> str:
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    lines = ["".join(sp["text"] for sp in l["spans"]) for x in a["blocks"] for l in x["lines"]]
    return re.sub(r"\s+", " ", " ".join(lines).replace(" ", " "))


# a dead key (« ^ » then « e ») and an IME in several steps (k, か, かん, かんじ, then 漢字 chosen)
COMPOSITIONS = {
    "dead_key": (["^"], "ê"),
    "ime": (["k", "か", "かん", "かんじ", "漢字"], "漢字"),
}


@pytest.mark.parametrize("how", list(COMPOSITIONS))
@pytest.mark.parametrize("where", list(SELECTIONS))
def test_a_composition_over_a_selection_gives_its_text_once(page, ui, where, how):
    """The composed text replaces the selection once, in the zone and in the passages « Valider » sends."""
    steps, final = COMPOSITIONS[how]
    zone = _open_mixed(page, ui)
    old = page.evaluate(ZONE_TEXT)
    if SELECTIONS[where] is None:
        page.keyboard.press("Control+a")
        start, end = 0, len(old)
    else:
        got = page.evaluate(SELECT, list(SELECTIONS[where]))
        if not got or not got["startsPassage"]:
            raise RuntimeError(f"precondition: the selection is not the one wanted: {got!r}")
        start, end = got["start"], got["end"]
    expected = old[:start] + final + old[end:]
    cdp = page.context.new_cdp_session(page)
    for step in steps:
        cdp.send("Input.imeSetComposition", {"text": step, "selectionStart": len(step), "selectionEnd": len(step)})
        page.wait_for_timeout(60)
        composing = page.evaluate(ZONE_TEXT)
        assert composing == old[:start] + step + old[end:], (
            f"while composing {step!r} the zone holds {composing[max(0, start - 10):start + 12]!r}")
    cdp.send("Input.insertText", {"text": final})
    page.wait_for_timeout(200)
    shown = page.evaluate(ZONE_TEXT)
    assert shown == expected, f"the zone holds {shown[max(0, start - 10):start + 12]!r}, not {final!r} once"
    assert page.evaluate(BEFORE_CARET) == expected[:start + len(final)], "the caret is not right after the text"
    foreign = page.evaluate("() => document.querySelector('.e07-zone').querySelectorAll(':not(.e07-span):not(br)').length")
    assert foreign == 0, f"{foreign} element(s) the page does not write stayed in the zone"

    sent = []
    page.on("request", lambda r: sent.append(json.loads(r.post_data)) if r.url.endswith("/api/richtext/write") else None)
    page.get_by_role("button", name="Valider", exact=True).click()
    for _ in range(50):
        if sent:
            break
        page.wait_for_timeout(100)
    assert sent, "« Valider » sent nothing"
    written = "".join(p["text"] for p in sent[0]["passages"])
    assert written == expected.replace(" ", " "), f"« Valider » sends {written[:80]!r}"


@pytest.mark.parametrize("where", list(SELECTIONS))
def test_a_dead_key_over_a_selection_gives_its_letter_once(page, ui, where):
    zone = _open_mixed(page, ui)
    old = page.evaluate(ZONE_TEXT)
    if SELECTIONS[where] is None:
        page.keyboard.press("Control+a")
        start, end = 0, len(old)
        if page.evaluate("() => getSelection().toString().length") < len(old.strip()):
            raise RuntimeError("precondition: Ctrl+A does not select the whole zone")
    else:
        got = page.evaluate(SELECT, list(SELECTIONS[where]))
        if not got or not got["startsPassage"] or got["text"] != SELECTIONS[where][0][:SELECTIONS[where][1]]:
            raise RuntimeError(f"precondition: the selection is not the one wanted: {got!r}")
        start, end = got["start"], got["end"]
    expected = old[:start] + "ê" + old[end:]

    cdp = page.context.new_cdp_session(page)
    cdp.send("Input.imeSetComposition", {"text": "^", "selectionStart": 1, "selectionEnd": 1})
    page.wait_for_timeout(100)
    composing = page.evaluate(ZONE_TEXT)
    if composing != old[:start] + "^" + old[end:]:
        raise RuntimeError(f"precondition: the dead key is not composing in place of the selection: {composing!r}")
    cdp.send("Input.insertText", {"text": "ê"})  # « e » pressed: the composition is committed as « ê »
    page.wait_for_timeout(200)

    shown = page.evaluate(ZONE_TEXT)
    assert shown == expected, (
        f"the zone holds {shown[max(0, start - 10):start + 12]!r} where the dead key and « e » "
        f"should give {expected[max(0, start - 10):start + 12]!r}")
    assert page.evaluate(BEFORE_CARET) == expected[:start + 1], "the caret is not right after the composed letter"

    page.get_by_role("button", name="Valider", exact=True).click()
    zone.wait_for(state="detached")
    text = _page_text(page)
    assert "^" not in text, f"the dead key « ^ » is written into the PDF: {text[:200]!r}"
    around = re.sub(r"\s+", " ", expected[max(0, start - 8):start + 9]).strip()
    assert around in text, f"the PDF does not read back {around!r}: {text[:200]!r}"
