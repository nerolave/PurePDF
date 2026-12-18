"""Step 09, style pass of lot A: the three ways of signing are not shown under "Signature".

Recipe point 4: "`ajouter` vers Ajouter, les trois façons de signer visibles sous « Signature »".
Mock-up (src/B.html, view "Ajouter"): between the command "Signature" and the command "Cocher",
``<div class="trio">`` holds three buttons "Image", "Dessiner", "Saisir son nom", each an icon over
its name (.trio: grid of three columns, gap 6 px, margin 2px 0 6px 58px; button: radius 9 px,
background --chrome-2, inset line of 1 px).
The application lists Texte, Signature, Cocher and the tip: no trio, and app.css has no rule for
`.trio button`.

Expected: with the task "Ajouter" open, three visible buttons named "Image", "Dessiner" and
"Saisir son nom" in the panel, placed between the rows "Signature" and "Cocher", each with the
box of the mock-up within 1 px (width, height) and its radius.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

NAMES = ["Image", "Dessiner", "Saisir son nom"]
MOCK_NAMES = ["Image", "Dessiner", "Taper son nom"]  # step 61: the mock-up keeps the label of step 09

_TRIO = """([root, names]) => {
  const top = document.querySelector(root);
  const visible = (e) => e.getClientRects().length > 0;
  const rows = Array.from(top.querySelectorAll('.cmd')).filter(visible);
  const row = (label) => rows.find((r) => (r.querySelector('b') || r).textContent.trim() === label);
  const sign = row('Signature'), tick = row('Cocher');
  const buttons = Array.from(top.querySelectorAll('button')).filter(visible);
  return {
    signature: sign ? sign.getBoundingClientRect().bottom : null,
    cocher: tick ? tick.getBoundingClientRect().top : null,
    trio: names.map((n) => {
      const b = buttons.find((e) => !e.classList.contains('cmd') && e.textContent.trim() === n);
      if (!b) return null;
      const r = b.getBoundingClientRect(), cs = getComputedStyle(b);
      return {top: r.top, bottom: r.bottom, width: r.width, height: r.height, radius: cs.borderRadius,
              icon: !!b.querySelector('svg')};
    }),
  };
}"""


def test_three_ways_of_signing_shown_under_signature(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    ui.open_task(page, "Ajouter")
    got = page.evaluate(_TRIO, ["#side", NAMES])
    # precondition: the rows Signature and Cocher are shown, Signature above Cocher
    assert got["signature"] is not None and got["cocher"] is not None and got["signature"] <= got["cocher"]
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        mock.goto(aide.mockup_url("principal", "clair") + "&mode=ajouter")
        mock.wait_for_function("document.documentElement.dataset.ready === '1'")
        want = mock.evaluate(_TRIO, [".pview:not([hidden])", MOCK_NAMES])
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert all(want["trio"]), f"mock-up without its trio: {want}"
    gaps = []
    for name, a, m in zip(NAMES, got["trio"], want["trio"]):
        if a is None:
            gaps.append(f"{name!r}: no such button under Signature (mock-up: {m['width']:g} x {m['height']:g} px,"
                        f" radius {m['radius']}, an icon over the name)")
            continue
        if not (a["top"] >= got["signature"] - 1 and a["bottom"] <= got["cocher"] + 1):
            gaps.append(f"{name!r}: not between the rows Signature and Cocher (top {a['top']:g}, bottom "
                        f"{a['bottom']:g}; Signature ends at {got['signature']:g}, Cocher starts at {got['cocher']:g})")
        for prop in ("width", "height"):
            if abs(a[prop] - m[prop]) > 1:
                gaps.append(f"{name!r} [{prop}]: app {a[prop]:g} px, mock-up {m[prop]:g} px")
        if a["radius"] != m["radius"]:
            gaps.append(f"{name!r} [border-radius]: app {a['radius']}, mock-up {m['radius']}")
        if not a["icon"]:
            gaps.append(f"{name!r}: no icon over the name")
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
