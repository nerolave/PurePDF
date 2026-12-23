"""Step 11, ergonomics pass: the header « Page N » of the list of Formulaire slides under the panel header.

Defect: since the help of the panel Formulaire (.panel-tip) sits between the header of the panel
(.ph) and its body, the body no longer finds that header as its previous sibling (overlay.js), the
offset --frm-top is never set, and on scroll the sticky header « Page N · n champs » of the list
(.frm-h) stops at the top of the panel, hidden behind the header of the panel: the user no longer
reads which page the fields shown belong to. It happens in a window of 1024 x 720, not only in a
low one; the kept test of step 09 (test_page_header_of_the_form_list_sticks_under_the_panel_header,
1024 x 420) falls for the same reason and passed before the step.

Expected (recipe point 13, the kept tests stay green; step 09): on scroll the header « Page N »
sticks under the header of the panel and stays readable, never beneath it.
"""

from __future__ import annotations

import test_e09_captures_aide as aide


class Precondition(Exception):
    """The scene of the test is not the one the defect needs."""


READ = """() => {
  const form = document.getElementById('panel-form');
  const ph = form.querySelector(':scope > .ph').getBoundingClientRect();
  const head = form.querySelector('.frm-h'), h = head.getBoundingClientRect();
  const hit = document.elementFromPoint(h.x + 20, h.y + h.height / 2);
  return {phBottom: ph.bottom, headTop: h.top, headBottom: h.bottom,
          readable: !!hit && head.contains(hit), over: hit ? (hit.id || hit.className) : null,
          scrollTop: document.querySelector('#side .pb').scrollTop};
}"""


def test_page_header_of_formulaire_stays_under_the_panel_header_at_1024_by_720(page, ui):
    # 560 high since the box of the messages left the panel (2026-12-23): at 720 the whole list is in sight
    page.set_viewport_size({"width": 1024, "height": 560})
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    ui.open_task(page, "Formulaire")
    page.wait_for_selector("#panel-form .frm-h")
    body = page.locator("#side .pb")
    # preconditions: the list is longer than the panel, and before the scroll its header is read
    if not body.evaluate("e => e.scrollHeight - e.clientHeight > 100"):
        raise Precondition("the list of Formulaire does not scroll at 1024 x 560")
    before = page.evaluate(READ)
    if not before["readable"] or before["headTop"] < before["phBottom"] - 1:
        raise Precondition(f"before the scroll the header « Page N » is not under the panel header: {before}")
    box = body.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, 400)
    page.wait_for_function("document.querySelector('#side .pb').scrollTop > 100")
    page.wait_for_timeout(200)
    got = page.evaluate(READ)
    assert got["headTop"] >= got["phBottom"] - 1 and got["readable"], (
        f"header « Page N » at {got['headTop']:.0f}..{got['headBottom']:.0f}, the panel header ends at "
        f"{got['phBottom']:.0f}; under the mouse there: {got['over']} (scrollTop {got['scrollTop']:.0f})")
