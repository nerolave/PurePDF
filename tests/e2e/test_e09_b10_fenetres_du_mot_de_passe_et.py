"""Step 09, style pass of lot A: the windows of the password and of "Enregistrer sous" have no
close button in their header.

Mock-up (src/B.html, the only window drawn, state #signature): ``.dlg-h{display:flex;
align-items:center;padding:16px 12px 4px 22px}`` holds the title and, at its right, ``<button
class="tb icon" aria-label="Fermer"><use href="#i-x"/>``: an icon button of 34 x 34 px, 12 px
from the right edge of the window, which makes the header 54 px high.
The application gives the two windows the same ``.dlg-h`` with the title alone: no button, a
header of 41.6 px, so the content starts 12.4 px higher than in the mock-up.

Expected: in the window of the password and in the window of "Enregistrer sous", the header
holds a visible icon button (#i-x) with the box of the mock-up within 1 px (size, distance to
the right edge of the window), and has the height of the mock-up within 1 px.
"""

from __future__ import annotations

import test_e09_captures_aide as aide
from fixtures import e01_pdfs

_HEADER = """(selector) => {
  const dialog = document.querySelector(selector);
  const head = dialog.querySelector('.dlg-h');
  const visible = (e) => e.getClientRects().length > 0;
  const button = Array.from(head.querySelectorAll('button')).find(visible);
  const dr = dialog.getBoundingClientRect(), hr = head.getBoundingClientRect();
  const br = button ? button.getBoundingClientRect() : null;
  const use = button ? button.querySelector('use') : null;
  return {height: hr.height,
          button: br ? {width: br.width, height: br.height, right: dr.right - br.right,
                        icon: use ? use.getAttribute('href') : null} : null};
}"""


def _compare(name, got, want, gaps):
    if abs(got["height"] - want["height"]) > 1:
        gaps.append(f"{name}, header [height]: app {got['height']:g} px, mock-up {want['height']:g} px")
    if got["button"] is None:
        gaps.append(f"{name}: no button in the header (mock-up: {want['button']})")
        return
    for prop in ("width", "height", "right"):
        if abs(got["button"][prop] - want["button"][prop]) > 1:
            gaps.append(f"{name}, button [{prop}]: app {got['button'][prop]:g} px, mock-up {want['button'][prop]:g} px")
    if got["button"]["icon"] != want["button"]["icon"]:
        gaps.append(f"{name}, button [icon]: app {got['button']['icon']}, mock-up {want['button']['icon']}")


def test_windows_have_the_close_button_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "signature", "clair")
        want = mock.evaluate(_HEADER, ".dlg")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want["button"] and want["button"]["icon"] == "#i-x" and round(want["height"]) == 54, want
    gaps = []
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save-as").click()
    page.wait_for_function("document.getElementById('save-dialog').open")
    _compare("Enregistrer sous", page.evaluate(_HEADER, "#save-dialog"), want, gaps)
    page.keyboard.press("Escape")
    page.wait_for_function("!document.getElementById('save-dialog').open")
    ui.open_bytes(page, "protege.pdf", e01_pdfs.encrypted_pdf())
    page.wait_for_function("document.getElementById('password-dialog').open")
    _compare("password", page.evaluate(_HEADER, "#password-dialog"), want, gaps)
    page.keyboard.press("Escape")
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
