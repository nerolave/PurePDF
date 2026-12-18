"""Step 09, style pass of lot B2: at 1024 px the pill of the tool Cocher holds more than it is wide.

Gap: in a window of 1024 x 720 the pill of Cocher is bounded to the page area (max-width
calc(100% - 24px), 536 px) but its commands are wider: the button « Quitter » runs out of the
pill by about 62 px and is drawn over the panel (its key « Échap » lies on the title « Ajouter »),
and the count of the marks (« Aucune marque ») and the instruction are squeezed to a width of 0,
so the count the recipe keeps in the pill (point 8) is not shown at all.

Expected, as the pill of the mock-up (src/B.html, ``.ctx``: ``max-width:calc(100% - 24px)``; state
#edition at 1024 px): nothing the pill holds goes past its right edge nor past the page area, and
the count of the marks is visible (notes.md, « Communs aux deux directions »: the pill of Cocher
carries « Dans un carré », the count of the marks, « Écrire les marques » and « Fermer »).
"""

from __future__ import annotations

import test_e09_captures_aide as aide

SIZE = (1024, 720)

# Per pill: how far its visible children run past its right edge and past the right edge of the
# page area (its offset parent), in px, and the width of the element that carries the count.
_MEASURE = """(sel) => {
  const pill = document.querySelector(sel);
  const p = pill.getBoundingClientRect();
  const area = pill.offsetParent.getBoundingClientRect();
  const kids = Array.from(pill.querySelectorAll('*')).filter((e) => e.getClientRects().length);
  const right = Math.max(p.right, ...kids.map((e) => e.getBoundingClientRect().right));
  const count = Array.from(pill.querySelectorAll('*')).find((e) => !e.children.length
    && /^(Aucune marque|\\d+ marques?)$/.test(e.textContent.trim()));
  return {past_pill: Math.round((right - p.right) * 10) / 10,
          past_area: Math.round((right - area.right) * 10) / 10,
          count_width: count ? Math.round(count.getBoundingClientRect().width * 10) / 10 : null};
}"""


def test_cocher_pill_keeps_its_commands_inside_itself_at_1024(page, ui, browser):
    page.set_viewport_size({"width": SIZE[0], "height": SIZE[1]})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    ui.command(page, "Cocher").click()
    page.wait_for_selector("#tool-pill:not([hidden])")
    page.mouse.move(1, 300)
    got = page.evaluate(_MEASURE, "#tool-pill")

    context = browser.new_context(viewport={"width": SIZE[0], "height": SIZE[1]}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "edition", "clair")
        want = mock.evaluate(_MEASURE, ".ctx:not([hidden])")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"

    gaps = []
    if got["past_pill"] > want["past_pill"] + 1:
        gaps.append(f"the commands run {got['past_pill']} px past the right edge of the pill"
                    f" (mock-up {want['past_pill']} px)")
    if got["past_area"] > max(0, want["past_area"]) + 1:
        gaps.append(f"the commands run {got['past_area']} px past the page area, over the panel"
                    f" (mock-up {want['past_area']} px)")
    if not got["count_width"]:
        gaps.append(f"the count of the marks is {got['count_width']} px wide: not shown")
    assert not gaps, "pill of Cocher at 1024 px: " + " ; ".join(gaps)
