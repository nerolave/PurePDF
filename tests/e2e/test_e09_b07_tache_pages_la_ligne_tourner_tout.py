"""Step 09, style pass of lot A: the row "Tourner toutes les pages" has no sentence of explanation.

Mock-up (src/B.html, view "Pages"): ``<label class="cmd"><span class="ci" style="background:none;
box-shadow:none"><span class="swt"></span></span><span class="ct"><b>Tourner toutes les pages</b>
<small>Activé, les deux boutons « Tourner » ci-dessus tournent tout le document, pas seulement les pages choisies</small></span></label>``: a command row
like the others, the switch in the 38 px icon box, the name in bold and the sentence under it
(.ct small: 12 px, colour --muted); the row is 68.3 px high at 1440 px (sentence on two lines).
The application shows the switch and the name only (label.pages-all): no sentence, row of 56 px,
so every row below sits 12 px higher than in the mock-up.

Expected: the row of "Tourner toutes les pages" shows the sentence of the mock-up in a small of
12 px, colour of the other sentences, and has the height of the mock-up within 1 px.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

SENTENCE = "Activé, les deux boutons « Tourner » ci-dessus tournent tout le document, pas seulement les pages choisies"

_ROW = """(root) => {
  const top = document.querySelector(root);
  const visible = (e) => e.getClientRects().length > 0;
  const row = Array.from(top.querySelectorAll('label, .cmd')).filter(visible)
    .find((e) => e.textContent.includes('Tourner toutes les pages'));
  if (!row) return null;
  const small = Array.from(row.querySelectorAll('small')).find(visible);
  const other = Array.from(top.querySelectorAll('.cmd .ct small')).filter(visible).find((s) => !row.contains(s));
  const cs = small ? getComputedStyle(small) : null;
  return {height: row.getBoundingClientRect().height,
          sentence: small ? small.textContent.replace(/\\s+/g, ' ').trim() : null,
          size: cs ? cs.fontSize : null, colour: cs ? cs.color : null,
          other: other ? getComputedStyle(other).color : null};
}"""


def test_switch_row_has_the_sentence_and_the_height_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    ui.open_task(page, "Pages")
    got = page.evaluate(_ROW, "#side")
    assert got is not None, "precondition: the row of Tourner toutes les pages is shown in the task Pages"
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        mock.goto(aide.mockup_url("principal", "clair") + "&mode=pages")
        mock.wait_for_function("document.documentElement.dataset.ready === '1'")
        want = mock.evaluate(_ROW, ".pview:not([hidden])")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want and want["sentence"] == SENTENCE, f"mock-up: {want}"
    gaps = []
    if got["sentence"] != SENTENCE:
        gaps.append(f"sentence: app {got['sentence']!r}, mock-up {SENTENCE!r}")
    else:
        if got["size"] != want["size"]:
            gaps.append(f"sentence [font-size]: app {got['size']}, mock-up {want['size']}")
        if got["colour"] != want["colour"]:
            gaps.append(f"sentence [color]: app {got['colour']}, mock-up {want['colour']}")
    if abs(got["height"] - want["height"]) > 1:
        gaps.append(f"row [height]: app {got['height']:g} px, mock-up {want['height']:g} px")
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
