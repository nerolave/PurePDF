"""B23: text pasted or typed over a selection that starts a passage shows a formatting it is not written with.

In the zone of "Modifier le paragraphe" on the mixed paragraph of the "rapport", a
selection from the first letter of the bold passage to the middle of the italic one,
replaced by a paste (Ctrl+V of a plain text) or by typing, puts the new text into a <b>
element the browser makes (typing style of the deleted start) inside a regular passage:
the zone shows it bold, the Gras button says it is not, and « Valider » writes it regular.

Expected: what the zone shows is what is written (recipe points 8, 9 and 13): the
inserted text has in the zone the weight, the style and the size the page read back
after « Valider » gives it (spans of /api/richtext/analyze, read from the page by
PyMuPDF), and the Gras button under the caret says the same weight.
"""

from __future__ import annotations

import pytest

from fixtures import e07_pdfs

INSERTED = "QQQ"


def _open_mixed(page, ui):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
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
    return zone, s


def _select_bold_to_italic(page):
    chosen = page.evaluate("""() => {
        const spans = [...document.querySelectorAll('.e07-zone .e07-span')];
        const b = spans.findIndex(s => s.dataset.bold === 'true');
        const i = spans.findIndex((s, k) => k > b && s.dataset.italic === 'true');
        if (b < 0 || i < 0) return null;
        const r = document.createRange();
        r.setStart(spans[b].firstChild, 0);
        r.setEnd(spans[i].firstChild, 4);
        const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
        return r.toString();
    }""")
    if not chosen or not chosen.startswith("un passage gras"):
        raise RuntimeError(f"precondition: the selection does not start the bold passage: {chosen!r}")


SHOWN = """(needle) => {
    const zone = document.querySelector('.e07-zone');
    const w = document.createTreeWalker(zone, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) if (n.data.includes(needle)) {
        const cs = getComputedStyle(n.parentNode);
        return {bold: Number(cs.fontWeight) >= 600, italic: cs.fontStyle !== 'normal',
                px: parseFloat(cs.fontSize),
                pressed: document.querySelector('.e07-bar button[aria-label=Gras]').getAttribute('aria-pressed'),
                foreign: zone.querySelectorAll(':not(.e07-span):not(br)').length};
    }
    return null;
}"""


@pytest.mark.parametrize("gesture", ["paste", "type"])
def test_text_put_over_the_start_of_a_passage_is_written_as_it_is_shown(page, ui, gesture):
    zone, scale = _open_mixed(page, ui)
    _select_bold_to_italic(page)
    if gesture == "paste":
        page.evaluate("t => navigator.clipboard.writeText(t)", INSERTED)
        if page.evaluate("() => navigator.clipboard.readText()") != INSERTED:
            raise RuntimeError("precondition: the clipboard does not hold the text")
        page.keyboard.press("Control+v")
    else:
        page.keyboard.type(INSERTED)
    page.wait_for_timeout(300)
    shown = page.evaluate(SHOWN, INSERTED)
    if shown is None:
        raise RuntimeError("precondition: the inserted text is not in the zone")
    page.get_by_role("button", name="Valider", exact=True).click()
    zone.wait_for(state="detached")
    after = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    spans = [sp for x in after["blocks"] for l in x["lines"] for sp in l["spans"] if INSERTED in sp["text"]]
    assert spans, "the inserted text does not read back from the PDF"
    w = spans[0]
    assert shown["bold"] == w["bold"], (
        f"the zone showed the inserted text {'bold' if shown['bold'] else 'regular'}, "
        f"« Valider » wrote it {'bold' if w['bold'] else 'regular'} (span read back: {w})")
    assert shown["italic"] == w["italic"], f"italic shown {shown['italic']}, written {w['italic']} ({w})"
    assert abs(shown["px"] / scale - w["size"]) < 0.3, f"size shown {shown['px'] / scale:.1f}, written {w['size']}"
    assert shown["pressed"] == ("true" if w["bold"] else "false"), (
        f"the Gras button under the caret says {shown['pressed']}, the text is written bold={w['bold']}")
    assert shown["foreign"] == 0, f"{shown['foreign']} element(s) the page does not write stayed in the zone"


# Every other gesture over the same selection, and Ctrl+Z after it: the zone keeps only
# passages and line breaks, each passage shown as it is written, and undo gives the text back.
CHECK = """() => {
    const zone = document.querySelector('.e07-zone');
    const bad = [];
    for (const e of zone.querySelectorAll('*')) {
        if (e.nodeName === 'BR') { if (e.parentNode !== zone) bad.push('br nested'); continue; }
        if (!e.classList.contains('e07-span') || e.parentNode !== zone) { bad.push(e.outerHTML); continue; }
        const cs = getComputedStyle(e);
        if ((Number(cs.fontWeight) >= 600) !== (e.dataset.bold === 'true')) bad.push('bold ' + e.outerHTML);
        if ((cs.fontStyle !== 'normal') !== (e.dataset.italic === 'true')) bad.push('italic ' + e.outerHTML);
    }
    const sel = getSelection();
    return {bad, text: zone.innerText, html: zone.innerHTML.length,
            caret: sel.rangeCount && zone.contains(sel.anchorNode)};
}"""


@pytest.mark.parametrize("gesture", ["Delete", "Backspace", "Enter", "Control+b", "Shift+Enter", "drop", "type", "browser-bold"])
def test_no_gesture_leaves_a_form_the_page_does_not_write(page, ui, gesture):
    zone, scale = _open_mixed(page, ui)
    _select_bold_to_italic(page)
    before = page.evaluate(CHECK)
    if gesture == "drop":
        page.evaluate("""() => {
            const z = document.querySelector('.e07-zone'); const dt = new DataTransfer();
            dt.setData('text/plain', 'DROP'); dt.setData('text/html', '<b style="color:red">DROP</b>');
            const r = z.getBoundingClientRect();
            z.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, clientX: r.left + 5, clientY: r.top + 5, bubbles: true, cancelable: true}));
        }""")
    elif gesture == "type":
        page.keyboard.type("QQQ")
    elif gesture == "browser-bold":
        # an element made by the browser's own formatting command: melted into passages
        page.evaluate("() => { document.execCommand('bold'); getSelection().collapseToEnd(); }")
    else:
        page.keyboard.press(gesture)
    page.wait_for_timeout(100)
    first = page.evaluate(CHECK)
    assert not first["bad"], first
    page.keyboard.type("ZZ")
    page.wait_for_timeout(200)
    got = page.evaluate(CHECK)
    assert not got["bad"], got
    assert got["caret"]
    assert "ZZ" in got["text"]
    page.keyboard.press("Control+z")
    page.wait_for_timeout(200)
    u = page.evaluate(CHECK)
    assert not u["bad"], u
    assert u["text"] != got["text"]
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+z")
    page.wait_for_timeout(200)
    u2 = page.evaluate(CHECK)
    assert not u2["bad"], u2
    for _ in range(4):
        page.keyboard.press("Control+z")
    page.wait_for_timeout(200)
    assert page.evaluate(CHECK)["text"] == before["text"]
