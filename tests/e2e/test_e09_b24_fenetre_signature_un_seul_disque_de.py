"""Step 09, style pass of lot B2: the Signature window shows one colour disc, the mock-up three.

Gap: on the tab « Dessiner » of the Signature window, « Couleur » is followed by a single round
disc of 32 px (the colour field, ringed in amber); the choice of another ink goes through the
colour picker of the system.

Expected, as the mock-up (src/B.html, ``.sws`` and ``.swatch``; state #signature, capture
B-signature.png): « Couleur » is followed by three round discs of 32 px, 12 px apart (#111,
#1b2f6b, #2457c5), the chosen one ringed (``.swatch.is-on``: 2 px of the window colour then 2 px
of amber), so that an ink is chosen in one click.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

SIZE = (1440, 900)

# The round discs of 32 px drawn in the window: a colour field or any element with a round
# border radius of that size (the close cross is 34 px with a radius of 6 px, the tabs are wide).
_DISCS = """(sel) => {
  const root = document.querySelector(sel);
  return Array.from(root.querySelectorAll('*')).filter((e) => {
    if (!e.getClientRects().length) return false;
    const r = e.getBoundingClientRect();
    if (Math.abs(r.width - 32) > 1 || Math.abs(r.height - 32) > 1) return false;
    const radius = getComputedStyle(e).borderTopLeftRadius;
    return radius.endsWith('%') ? parseFloat(radius) >= 50 : parseFloat(radius) >= 16;
  }).length;
}"""


def test_signature_window_shows_the_three_ink_colours_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": SIZE[0], "height": SIZE[1]})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    dialog = ui.signature_tab(page, "Dessiner")
    assert dialog.get_by_text("Couleur", exact=True).is_visible(), "set up: no option « Couleur » in the window"
    got = page.evaluate(_DISCS, "dialog.sig-dlg[open]")

    context = browser.new_context(viewport={"width": SIZE[0], "height": SIZE[1]}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "signature", "clair")
        want = mock.evaluate(_DISCS, ".scrim .dlg")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want == 3, f"set up: the mock-up shows {want} colour discs, 3 expected"
    assert got >= want, (f"colour discs of 32 px after « Couleur » in the Signature window:"
                         f" application {got}, mock-up {want}")
