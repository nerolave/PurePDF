"""Step 09, style pass (tour 3): in the help box of the task "Pages", a line ends on an opening
guillemet cut from its word.

Mock-up (src/B.html, state #principal, capture B-clair.png): the guillemets of the help boxes
hold to their word by a no-break space (``«&nbsp;Sauvegarder dans un nouveau PDF&nbsp;»``); at
1440 px the lines break as "... une vignette ajoute" / "« Sauvegarder dans un nouveau PDF » et" /
"« Insérer un PDF après cette page ».".
The application (text of the tips in core.js): plain spaces inside the guillemets; at 1440 px
the lines break as "... une vignette ajoute «" / "Sauvegarder dans un nouveau PDF » et «" /
"Insérer un PDF après cette page ».": two lines end on an orphan guillemet.

Expected: as in the mock-up, no line of the help box ends on "«" nor starts with "»".
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_LINES = """(root) => {
  const tip = Array.from(document.querySelector(root).querySelectorAll('.tip')).find((e) => e.getClientRects().length);
  if (!tip) return null;
  const walker = document.createTreeWalker(tip, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  const lines = [];
  let top = null;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    for (let i = 0; i < node.length; i++) {
      range.setStart(node, i);
      range.setEnd(node, i + 1);
      const rects = range.getClientRects();
      if (!rects.length || !rects[0].width) continue;
      if (top === null || rects[0].top > top + 4) { lines.push(''); top = rects[0].top; }
      lines[lines.length - 1] += node.data[i];
    }
  }
  return lines.map((l) => l.replace(/\\u00a0|\\u202f/g, ' ').trim()).filter(Boolean);
}"""


def _orphans(lines):
    return [line for line in lines if line.endswith("«") or line.startswith("»")]


def test_guillemets_of_the_help_box_hold_to_their_word(page, ui, browser, server):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    page.locator("#side .tip").first.wait_for(state="visible")
    got = page.evaluate(_LINES, "#side")
    assert got and any("«" in line for line in got), f"precondition: the help box of Pages quotes a command: {got}"
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "principal", "clair")
        want = mock.evaluate(_LINES, ".panel .pview:not([hidden])")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want and any("«" in line for line in want) and not _orphans(want), want
    assert not _orphans(got), (
        "help box of Pages, lines that end on an opening guillemet or start with a closing one: "
        f"{_orphans(got)}; lines of the mock-up: {want}")
