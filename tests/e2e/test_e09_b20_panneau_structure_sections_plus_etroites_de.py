"""Step 09, style pass (tour 3): in the panel "Structure", the sections are 12 px narrower than
in the mock-up, set in by 6 px on each side.

Mock-up (src/B.html, state #structure, capture B-clair-structure.png): a section ``.acc`` fills
the body of the panel but its margin of 4 px: at 1440 px it starts at x = 1073 and is 287 px
wide (its fields are 195 px wide, its chevron ends at 1360).
The application: the list of the sections has a padding of 6 px on each side
(``.acc-list``), so a section starts at x = 1079 and is 275 px wide (fields of 183 px, chevron
ending at 1354): headers, fields and chevrons are out of line with the header of the panel.

Expected: the first section starts where the mock-up puts it and has its width (0.5 px of
tolerance).
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_SECTION = """(root) => {
  const box = Array.from(document.querySelector(root).querySelectorAll('.acc')).find((e) => e.getClientRects().length);
  if (!box) return null;
  const r = box.getBoundingClientRect();
  return {x: Math.round(r.x * 10) / 10, width: Math.round(r.width * 10) / 10};
}"""


def test_structure_sections_have_the_width_of_the_mockup(page, ui, browser, server):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    ui.open_task(page, "Structure")
    page.locator("#structure-title").wait_for(state="visible")
    got = page.evaluate(_SECTION, "#side")
    assert got is not None, "precondition: the panel Structure shows a section"
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "structure", "clair")
        want = mock.evaluate(_SECTION, ".panel .pview:not([hidden])")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want == {"x": 1073, "width": 287}, want
    assert abs(got["x"] - want["x"]) <= 0.5 and abs(got["width"] - want["width"]) <= 0.5, (
        f"first section of Structure: application {got}, mock-up {want}")
