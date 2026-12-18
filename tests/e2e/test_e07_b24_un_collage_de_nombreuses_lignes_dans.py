"""B24: a paste of many lines into the editing zone freezes the page a time that grows as the square of the lines.

pastePlain (the B16 fix) inserts a pasted text line after line, one insertText and one
insertLineBreak per line, each one an input of the zone that places it again: 500
lines (about 5 kB) hold the page about 1 s, 2000 lines (about 20 kB) about 16 s, during
which the window does not answer (measured on the running application of tour 4).

Expected: a paste into the zone is answered in a few seconds, whatever the number of
its lines, as a paste of the same text on one line (the text is then refused at
« Valider » if it exceeds 5000 characters, without effect on the document).

The test does not time the paste, a duration that falls on either side of a limit with
the load of the machine: it counts the calls to ``document.execCommand`` that one paste
makes (each one an edit of the zone that places it again), wrapped in the page. A paste
answered whatever its size makes a number of edits that does not grow with its lines;
pastePlain makes one insertText and one insertLineBreak per line, 2 N - 1 for N lines.
"""

from __future__ import annotations

import pytest

from fixtures import e07_pdfs

LINES = 200
LIMIT = 4  # edits of the zone for one paste, whatever its number of lines

COUNT = """() => {
  window.__edits = 0;
  const run = Document.prototype.execCommand;
  document.execCommand = function (...args) { window.__edits += 1; return run.apply(this, args); };
}"""


def test_a_paste_of_many_lines_is_answered_in_a_few_seconds(page, ui):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    b = next(x for x in a["blocks"] if x["type"] == "paragraphe")
    ui.command(page, "Modifier le paragraphe").click()
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    r = b["display_rect"]
    page.locator("#page-image").click(position={"x": (r[0] + r[2]) / 2 * s, "y": (r[1] + r[3]) / 2 * s})
    zone = page.locator(".e07-zone")
    zone.wait_for()
    zone.click()
    text = "\n".join(f"ligne {i}" for i in range(LINES))
    page.evaluate("t => navigator.clipboard.writeText(t)", text)
    held = page.evaluate("() => navigator.clipboard.readText()").replace("\r\n", "\n")
    if held.count("\n") != LINES - 1:
        raise RuntimeError("precondition: the clipboard does not hold the text")
    page.evaluate(COUNT)
    page.keyboard.press("Control+v")
    page.wait_for_function("n => document.querySelector('.e07-zone').innerText.includes('ligne ' + n)", arg=LINES - 1)
    edits = page.evaluate("window.__edits")
    assert edits <= LIMIT, f"a paste of {LINES} lines made {edits} edits of the zone (limit {LIMIT})"


def test_a_paste_of_several_lines_keeps_its_text_as_it_is(page, ui):
    """Step 23: the paste in one edit keeps the text: spaces in a row, characters of HTML,
    an empty line, a tab made a space, the passage of the caret kept (no foreign span)."""
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    b = next(x for x in a["blocks"] if x["type"] == "paragraphe")
    ui.command(page, "Modifier le paragraphe").click()
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    r = b["display_rect"]
    page.locator("#page-image").click(position={"x": (r[0] + r[2]) / 2 * s, "y": (r[1] + r[3]) / 2 * s})
    zone = page.locator(".e07-zone")
    zone.wait_for()
    zone.click()
    page.keyboard.press("Control+a")
    page.evaluate("t => navigator.clipboard.writeText(t)", "a  b <i>c</i> & d\n\nfin\tici")
    page.keyboard.press("Control+v")
    page.wait_for_function("() => document.querySelector('.e07-zone').innerText.includes('ici')")
    shown = page.evaluate("document.querySelector('.e07-zone').innerText").replace("\u00a0", " ")
    assert shown.rstrip("\n") == "a  b <i>c</i> & d\n\nfin ici", repr(shown)
    foreign = page.evaluate("""() => Array.from(document.querySelectorAll('.e07-zone *'))
        .filter(e => !(e.tagName === 'BR' || (e.tagName === 'SPAN' && e.classList.contains('e07-span'))))
        .map(e => e.outerHTML)""")
    assert foreign == [], foreign
