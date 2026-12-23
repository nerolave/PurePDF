"""Step 11, ergonomics pass: a new message is not shown while the box « Messages » is scrolled.

Defect: the box holds more lines than it shows. The user turns the wheel on it to read an older
line and leaves it there. A message that arrives then (an error, say) is written at the top of the
list, above what the box shows: the old lines stay in place, the line of the new message is not
seen in the box, and no bubble shows it either (the panel is open, the box is in the window). The
box looks frozen on old lines; an error is never seen.

Expected (recipe point 3, « Le plus récent s'affiche en haut », and point 6, a message is seen in
the box when the box is in view, in the bubble otherwise): after Editor.notify, the line of the new
message is seen in the scrolling area of the box, or the message shows in the bubble of the page.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

NEW = "L'opération « Remplacer » a échoué."

# The most recent line (last in the document) entirely inside the scrolling area of the box,
# or a bubble of the page that carries the text of the message.
NEW_MESSAGE_SHOWN = """(text) => {
  const area = document.querySelector('#msgbox .msgs').getBoundingClientRect();
  const lines = document.querySelectorAll('#messages .message');
  const last = lines[lines.length - 1];
  const r = last.getBoundingClientRect();
  const inBox = last.textContent === text && r.height > 0
    && r.top >= area.top - 0.5 && r.bottom <= area.bottom + 0.5;
  const bubble = Array.from(document.querySelectorAll('.toast'))
    .some((b) => b.getClientRects().length && b.textContent.includes(text));
  return {inBox, bubble, lineTop: r.top, lineBottom: r.bottom, areaTop: area.top, areaBottom: area.bottom,
          scrollTop: document.querySelector('#msgbox .msgs').scrollTop};
}"""


class Precondition(Exception):
    """The scene of the test is not the one the defect needs."""


def test_a_new_message_is_seen_while_the_box_is_scrolled(page, ui):
    ui.open_bytes(page, "dossier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier.pdf", 6)
    for i in range(30):
        page.evaluate("(t) => { Editor.notify('info', t); }", f"Message court {i}")
    area = page.locator("#msgbox .msgs")
    # preconditions: the 30 lines written (the opening wrote its own), more than the box shows,
    # the most recent seen at the top (step 85: its banner shows as well)
    written = page.locator("#messages .message", has_text="Message court").count()
    if written != 30:
        raise Precondition(f"the box holds {written} of the 30 lines written")
    if not area.evaluate("e => e.scrollHeight > e.clientHeight + 20"):
        raise Precondition("the box does not scroll with 30 lines")
    before = page.evaluate(NEW_MESSAGE_SHOWN, "Message court 29")
    if not before["inBox"]:
        raise Precondition(f"before the wheel the most recent line is not the one seen: {before}")
    # the gesture of a user: the wheel on the box, to read an older line
    area.hover()
    for _ in range(6):
        page.mouse.wheel(0, 120)
    page.wait_for_function("document.querySelector('#msgbox .msgs').scrollTop > 100")
    scrolled = page.evaluate(NEW_MESSAGE_SHOWN, "Message court 29")
    if scrolled["inBox"]:
        raise Precondition(f"the wheel did not move the box past its first line: {scrolled}")

    page.evaluate("(t) => { Editor.notify('error', t); }", NEW)
    page.wait_for_timeout(1000)  # past any smooth scroll of a fix; the bubble lives four seconds at least
    shown = page.evaluate(NEW_MESSAGE_SHOWN, NEW)
    assert shown["inBox"] or shown["bubble"], (
        "the new error is seen neither in the box (scrolled by the wheel) nor in a bubble: "
        f"line at {shown['lineTop']:.0f}..{shown['lineBottom']:.0f}, area of the box "
        f"{shown['areaTop']:.0f}..{shown['areaBottom']:.0f}, scrollTop {shown['scrollTop']:.0f}")
