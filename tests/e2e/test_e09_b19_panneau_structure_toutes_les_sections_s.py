"""Step 09, style pass (tour 3): the panel "Structure" opens with all its sections unfolded,
where the mock-up folds four of them.

Recipe point 4: "Structure, sections repliables". Mock-up (src/B.html, state #structure, capture
B-clair-structure.png): "Protection", "Signets", "Polices" and "Objets" are folded at opening
(``section.acc`` without ``open``: a row of 41 px, the chevron pointing right, a summary at the
right of the name: "Non protégé", "3 signets", "4 polices", "Détail du fichier"); only
"Métadonnées" and the pending redactions are unfolded, and the panel fits without scrolling.
The application: the six sections are unfolded at opening (Protection shows its password fields
under its summary "Non protégé", Signets "Aucun signet.", and so on, every chevron pointing
down), and the panel is 1025 px of content for 852 px of height.

Expected: each section that the mock-up folds at opening is folded at opening in the
application (its row is no higher than its header).
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_SECTIONS = """(root) => {
  const top = document.querySelector(root);
  const own = (e) => Array.from(e.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
  const out = {};
  for (const head of top.querySelectorAll('.acc-h')) {
    if (!head.getClientRects().length) continue;
    const box = head.closest('.acc');
    out[own(head)] = box.getBoundingClientRect().height <= head.getBoundingClientRect().height + 2;
  }
  return out;
}"""


def test_structure_sections_are_folded_as_in_the_mockup(page, ui, browser, server):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    ui.open_task(page, "Structure")
    page.locator("#structure-title").wait_for(state="visible")
    got = page.evaluate(_SECTIONS, "#side")
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "structure", "clair")
        want = mock.evaluate(_SECTIONS, ".panel .pview:not([hidden])")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    folded = sorted(name for name, is_folded in want.items() if is_folded)
    assert folded == ["Objets", "Polices", "Protection", "Signets"], want
    assert all(name in got for name in folded), f"precondition: the panel shows the sections {folded}: {got}"
    unfolded = [name for name in folded if not got[name]]
    assert not unfolded, f"sections folded at opening in the mock-up, unfolded in the application: {unfolded}"
