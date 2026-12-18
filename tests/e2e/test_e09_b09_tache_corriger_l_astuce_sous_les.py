"""Step 09, style pass of lot A: the task "Corriger" has no tip under its commands.

Mock-up (src/B.html, view "Corriger", after the command "Corriger le scan"): ``<div class="tip">
<svg class="ic"><use href="#i-bulb"/></svg><span>Le mot choisi s'ouvre ici, avec sa police, sa
taille et sa couleur, puis « Remplacer ».</span></div>``, the same box as the tips of "Pages" and
"Ajouter" (captures B-principal.png and B-clair.png, under "Corriger le scan").
The application builds the tip of "Pages" and of "Ajouter" but none for "Corriger".

Expected: with the task "Corriger" open, a visible .tip in the panel, with the bulb icon and the
sentence of the mock-up.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_TIP = """(root) => {
  const tip = Array.from(document.querySelectorAll(root + ' .tip')).find((e) => e.getClientRects().length);
  if (!tip) return null;
  const use = tip.querySelector('use');
  return {text: tip.textContent.replace(/\\s+/g, ' ').trim(), icon: use ? use.getAttribute('href') : null};
}"""


def test_task_corriger_shows_the_tip_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    ui.open_task(page, "Corriger")
    # precondition: the list of Corriger is the view shown
    assert page.locator("#side").get_by_role("button", name="Corriger le scan", exact=True).is_visible()
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        mock.goto(aide.mockup_url("principal", "clair") + "&mode=corriger")
        mock.wait_for_function("document.documentElement.dataset.ready === '1'")
        want = mock.evaluate(_TIP, ".pview:not([hidden])")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want and want["text"].startswith("Cliquez sur un mot : il s'ouvre ici") and want["icon"] == "#i-bulb", want
    got = page.evaluate(_TIP, "#side")
    if got:  # step 61: the application writes a no-break space before « : », the mock-up a plain one
        got["text"] = got["text"].replace("\u00a0", " ")
    assert got is not None, f"no tip shown in the task Corriger; mock-up: {want['text']!r} with {want['icon']}"
    assert got == want, f"tip of Corriger: app {got}, mock-up {want}"
