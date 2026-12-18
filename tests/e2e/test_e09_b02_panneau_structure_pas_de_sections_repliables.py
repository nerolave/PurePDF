"""Step 09, style pass of lot A: the panel "Structure" is not laid out as the folding sections of
the mock-up.

Recipe point 4: "Structure, sections repliables". Mock-up (src/B.html, state #structure, capture
B-clair-structure.png): each section is ``section.acc`` whose header is a button ``.acc-h``
(height 40 px, 13 px, weight 600, an icon of 17 px before the name, a chevron at the right);
in "Métadonnées" each row is ``label.mrow`` (grid ``84px minmax(0,1fr)``): the name at the left of
its input, 12.5 px, colour --muted; the panel scrolls as a whole (``.pb``), nothing scrolls
inside it.
The application: "Métadonnées" is an h3 of 15.2 px, weight 700, not a button, without icon nor
chevron; the name of a field sits over its input, 13 px, colour of the text; and the sections
live in a box of 360 px that scrolls inside the panel (a scroll area in a scroll area), which
hides the sections under the first.

Expected: the header of "Métadonnées" is a button of 40 px in 13 px / 600 with an icon and a
chevron, the name "Titre" is at the left of its input in 12.5 px muted, and the sections have
one scrolling ancestor in the panel, as in the mock-up.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_STRUCTURE = """(root) => {
  const top = document.querySelector(root);
  const visible = (e) => e.getClientRects().length > 0;
  const own = (e) => Array.from(e.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
  const all = Array.from(top.querySelectorAll('*')).filter(visible);
  const title = all.find((e) => own(e) === 'Métadonnées');
  const name = all.find((e) => own(e) === 'Titre');
  if (!title || !name) return null;
  const header = title.closest('button') || title;
  const hs = getComputedStyle(header), ns = getComputedStyle(name);
  const wrap = name.closest('label');
  const input = (wrap && wrap.querySelector('input') ? wrap : name.parentElement).querySelector('input');
  if (!input) return null;
  const nr = name.getBoundingClientRect(), ir = input.getBoundingClientRect();
  let scrollers = 0;
  for (let e = title.parentElement; e && top.contains(e); e = e.parentElement) {
    if (['auto', 'scroll'].includes(getComputedStyle(e).overflowY)) scrollers += 1;
  }
  return {
    'header is a button': header.tagName === 'BUTTON',
    'header height': Math.round(header.getBoundingClientRect().height),
    'header font-size': hs.fontSize, 'header font-weight': hs.fontWeight,
    'header icons': header.querySelectorAll('svg').length,
    'name of a field font-size': ns.fontSize, 'name of a field color': ns.color,
    'name at the left of its input': nr.right <= ir.left + 1 && nr.top < ir.bottom && nr.bottom > ir.top,
    'scroll areas around the sections': scrollers,
  };
}"""


def test_structure_panel_has_the_folding_sections_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    ui.open_task(page, "Structure")
    page.locator("#structure-title").wait_for(state="visible")
    got = page.evaluate(_STRUCTURE, "#side")
    assert got is not None, "precondition: the section Métadonnées and its field Titre are shown"
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "structure", "clair")
        want = mock.evaluate(_STRUCTURE, ".pview:not([hidden])")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want and want["header is a button"] and want["header height"] == 40, want
    gaps = [f"{name}: app {got[name]!r}, mock-up {value!r}" for name, value in want.items() if got[name] != value]
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
