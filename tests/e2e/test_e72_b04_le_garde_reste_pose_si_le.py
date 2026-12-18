"""Step 72, defect: the guard of the pinch stayed set when the lift of a finger was lost.

Review of round 2: the guard of the finger bridge (main.js) that refused every call changing the
document during a pinch fell only at the lift of the last finger, or at the next press. A lift that
never comes (the window loses the focus during the gesture) left every write at the keyboard refused
with no message, until the screen was touched again.

Expected: a pinch whose lift is lost changes nothing for the writes that follow. Imitated here as
the prompt of round 3 says: two fingers put on the page by the DevTools protocol with no
``touchEnd``, then, a second later, Ctrl+Z at the keyboard, which undoes.
"""

from __future__ import annotations

from test_e71_glisser_au_doigt import finger_page, open_doc  # noqa: F401
from test_e72_b02_le_garde_du_pincement_refuse_sans import field_created, wait_no_field
from test_e72_pincer import fingers, touches, viewer_centre


def test_a_write_at_the_keyboard_after_a_pinch_whose_lift_is_lost(finger_page, ui):
    page = finger_page
    field_created(page, ui)
    c = viewer_centre(page)
    at = (c[0], c[1] + 150)
    touches(page, "touchStart", fingers(at, 100))
    for k in range(1, 6):
        touches(page, "touchMove", fingers(at, 100 + 10 * k))
        page.wait_for_timeout(20)
    page.wait_for_timeout(1000)   # no lift: the fingers stay told as on the screen
    page.keyboard.press("Control+z")
    left = wait_no_field(page)
    assert left == 0, f"Ctrl+Z after a pinch with no lift did nothing: {left} field(s), " \
                      f"history {page.evaluate('Editor.state.doc.undo_label')!r}"
