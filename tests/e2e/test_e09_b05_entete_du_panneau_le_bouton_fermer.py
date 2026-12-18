"""Step 09, style pass of lot A: the header of the panel has no "Fermer le panneau" button.

Mock-up (src/B.html, header of every task view: ``<header class="ph">...<button class="tb icon"
aria-label="Fermer le panneau" title="Fermer le panneau" data-set="volet:ferme"><use
href="#i-x"/>``): an icon button of 34 x 34 px at the right of the title, 10 px from the right
edge of the panel, in the six tasks (it shows in every capture B-*.png, top right of the panel).
The application shows the title and the sentence alone: nothing at the right of the header.

Expected: in each task of the rail, a visible button named "Fermer le panneau" in the panel,
its box equal to the one of the mock-up within 1 px (position relative to the panel), with the
icon #i-x.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

TASKS = {"pages": "Pages", "ajouter": "Ajouter", "corriger": "Corriger", "formulaire": "Formulaire",
         "structure": "Structure", "convertir": "Convertir"}

_BOX = """([panel, button]) => {
  const p = document.querySelector(panel);
  const b = Array.from(document.querySelectorAll(button)).find((e) => e.getClientRects().length);
  if (!p || !b) return null;
  const pr = p.getBoundingClientRect(), br = b.getBoundingClientRect();
  const use = b.querySelector('use');
  return {right: pr.right - br.right, top: br.top - pr.top, width: br.width, height: br.height,
          icon: use ? use.getAttribute('href') : null};
}"""


def test_panel_header_has_the_close_button_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    mock = context.new_page()
    gaps = []
    try:
        for key, name in TASKS.items():
            ui.open_task(page, name)
            # precondition: the panel is open on that task and shows its title
            assert page.locator("#side h2").filter(visible=True).first.inner_text() == name
            mock.goto("about:blank")
            mock.goto(aide.mockup_url("principal", "clair") + f"&mode={key}")
            mock.wait_for_function("document.documentElement.dataset.ready === '1'")
            want = mock.evaluate(_BOX, [".panel", ".pview:not([hidden]) .ph button.tb.icon"])
            assert want and want["icon"] == "#i-x", f"mock-up without its close button in {name}: {want}"
            got = page.evaluate(_BOX, ["#side", '#side button[aria-label="Fermer le panneau"]'])
            if got is None:
                gaps.append(f"{name}: no visible button \"Fermer le panneau\" in the panel "
                            f"(mock-up: {want['width']:g} x {want['height']:g} px, {want['right']:g} px "
                            f"from the right edge, {want['top']:g} px from the top)")
                continue
            for prop in ("right", "top", "width", "height"):
                if abs(got[prop] - want[prop]) > 1:
                    gaps.append(f"{name} [{prop}]: app {got[prop]:g} px, mock-up {want[prop]:g} px")
            # step 67 (decision of the human, 2026-12-10): the cross of the mock-up became an arrow
            if got["icon"] != "#i-chevr":
                gaps.append(f"{name} [icon]: app {got['icon']}, mock-up {want['icon']}")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
