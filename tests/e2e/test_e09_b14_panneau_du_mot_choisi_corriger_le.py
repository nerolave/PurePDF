"""Step 09, style pass of lot B1: in the panel of the chosen word (Corriger le texte), the help
box sits 12 px lower than in the mock-up.

Mock-up (src/B.html, state #mot, capture B-correction.png): under the facts of the word, the box
``.tip`` starts 14 px below the block that precedes it (``.tip{margin:14px 4px 0}``; the margin
of 12 px under ``.pf`` collapses with it).
The application: the same box starts 26 px below (12 + 14: the two margins do not collapse in
the flex column of the panel), so the box is 12 px lower in the panel than in the mock-up.

Expected: the gap between the help box and the block above it, and the place of the box in the
panel, are those of the mock-up (1 px of tolerance).
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_TIP = """(root) => {
  const top = document.querySelector(root);
  const visible = (e) => e.getClientRects().length > 0;
  const tip = Array.from(top.querySelectorAll('.tip')).find(visible);
  if (!tip) return null;
  let above = tip.previousElementSibling;
  while (above && !visible(above)) above = above.previousElementSibling;
  if (!above) return null;
  const t = tip.getBoundingClientRect();
  return {gap: Math.round((t.top - above.getBoundingClientRect().bottom) * 10) / 10,
          top: Math.round((t.top - top.getBoundingClientRect().top) * 10) / 10};
}"""


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def test_help_box_of_the_chosen_word_sits_as_in_the_mockup(page, ui, browser, server):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    page.locator('.thumb[data-page="0"] .sheet').click()
    ui.command(page, "Corriger le texte").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(300)
    _on_page(page, 90, 83)
    page.wait_for_selector("#panel-slot .ph .back")
    page.mouse.move(1, 300)
    page.wait_for_timeout(300)
    got = page.evaluate(_TIP, "#side")
    assert got is not None, "precondition: the panel of the chosen word shows a help box under a block"
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "mot", "clair")
        want = mock.evaluate(_TIP, ".panel .pview:not([hidden])")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want is not None and want["gap"] == 14, want
    assert abs(got["gap"] - want["gap"]) <= 1 and abs(got["top"] - want["top"]) <= 1, (
        f"help box of the chosen word: {got['gap']} px under the block above it and {got['top']} px from the "
        f"top of the panel; mock-up {want['gap']} px and {want['top']} px")
