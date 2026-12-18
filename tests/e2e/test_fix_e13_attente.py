"""Fix e13-attente: ``written()`` of the step 13 page tests waits for the write it follows.

Defect (seen at the turn 2 net of step 21, 2026-11-18): ``test_e13_b08_point_4_en_page_le_cas``
failed once, then passed three times alone. ``written()`` waited for the last success line to
hold « Réglages enregistrés »; the messages are appended (``notify`` in core.js), so after a
first write the line of that write is still the last one, and the wait of a second write
passed at once, before the copy existed: the test read back a file not yet written.

Expected: after a second « Enregistrer avec ces réglages… » not yet carried out (its save
dialog still open), ``written()`` does not pass on the line of the first write.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e06_protection import choose_target
from test_e13_protection import three_pages
from test_e13_protection_page import (OPEN_PW, new_opening, open_doc, press_write, task,
                                      write_file, written)


def test_written_does_not_pass_on_the_line_of_an_earlier_write(page, tmp_path, ui):
    path = write_file(tmp_path, three_pages())
    open_doc(page, ui, path)
    new_opening(page, OPEN_PW)
    press_write(page)
    choose_target(page, path, expected=path)
    written(page)
    task(page).get_by_label("Mot de passe des droits actuel").fill(OPEN_PW)
    press_write(page)
    expect(page.locator("#save-input")).to_be_visible()
    with pytest.raises(AssertionError):
        written(page)
