"""Step 11, ergonomics pass tour 2: the panel reopened does not show the line written while it was closed.

Defect: the user turns the wheel on the box « Messages » to read an older line, then closes the
panel (« Afficher ou masquer le panneau »). A message arrives: the bubble shows it, the line is
written in the box. The panel reopened, the box is back on the older lines the wheel had left
(scroll position restored); the line of the new message sits above the area of the box, unseen.

Expected (recipe point 6): « la ligne est écrite dans l'encadré, qui la montre quand le panneau se
rouvre ». After the panel reopens, the line of the new message lies inside the scrolling area of
the box.
"""

from __future__ import annotations

import test_e09_captures_aide as aide
from volet_droit import PanelToggle

NEW = "Erreur pendant que le panneau était fermé"

SEEN = """(text) => {
  const area = document.querySelector('#msgbox .msgs');
  const ar = area.getBoundingClientRect();
  const lines = document.querySelectorAll('#messages .message');
  const last = lines[lines.length - 1];
  const r = last.getBoundingClientRect();
  return {text: last.textContent, seen: last.textContent === text && r.height > 0
            && r.top >= ar.top - 0.5 && r.bottom <= ar.bottom + 0.5,
          lineTop: r.top, lineBottom: r.bottom, areaTop: ar.top, areaBottom: ar.bottom,
          scrollTop: area.scrollTop};
}"""


class Precondition(Exception):
    """The scene of the test is not the one the defect needs."""


def test_the_reopened_panel_shows_the_line_written_while_it_was_closed(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    ui.open_bytes(page, "dossier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier.pdf", 6)
    for i in range(30):
        page.evaluate("(t) => { Editor.notify('info', t); }", f"Message court {i}")
    area = page.locator("#msgbox .msgs")
    if not area.evaluate("e => e.scrollHeight > e.clientHeight + 20"):
        raise Precondition("the box does not scroll with 30 lines")
    # the gesture of a user: the wheel on the box, to read an older line
    area.hover()
    for _ in range(6):
        page.mouse.wheel(0, 120)
    page.wait_for_function("document.querySelector('#msgbox .msgs').scrollTop > 100")
    toggle = PanelToggle(page)
    toggle.click()
    page.wait_for_function("document.getElementById('app-frame').dataset.volet === 'ferme'")
    page.evaluate("(t) => { Editor.notify('error', t); }", NEW)
    written = page.locator("#messages .message.error", has_text=NEW).count()
    if written != 1:
        raise Precondition(f"the line of the message is not written in the box ({written})")
    toggle.click()
    page.wait_for_function("document.getElementById('app-frame').dataset.volet !== 'ferme'")
    page.wait_for_timeout(500)  # past any smooth scroll of a fix
    shown = page.evaluate(SEEN, NEW)
    assert shown["seen"], (
        "the panel reopened, the line written while it was closed is not seen in the box: "
        f"line at {shown['lineTop']:.0f}..{shown['lineBottom']:.0f}, area of the box "
        f"{shown['areaTop']:.0f}..{shown['areaBottom']:.0f}, scrollTop {shown['scrollTop']:.0f}")
