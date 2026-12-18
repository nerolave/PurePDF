"""Step 13, defect B08: point 4 in the page, the case « Garder l'actuel » was judged too loosely.

Defect: ``test_e13_protection_page.py`` read only ``authenticate`` of the old opening
password on the written copy; ``authenticate`` gives 1 on a PDF without encryption, so a
« Garder l'actuel » that wrote the copy without its password passed.

Expected (recipe 13, point 4): written with « Garder l'actuel », the file read back in a new
process asks a password (``needs_pass``), opens with the old opening password and refuses a
wrong one.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e06_protection import choose_target
from test_e13_protection import reread, three_pages
from test_e13_protection_page import (OPEN_PW, new_opening, open_doc, press_write, task,
                                      write_file, written)


def test_keep_the_current_opening_password_still_protects_the_copy(page, tmp_path, ui):
    path = write_file(tmp_path, three_pages())
    open_doc(page, ui, path)
    new_opening(page, OPEN_PW)
    press_write(page)
    choose_target(page, path, expected=path)
    written(page)
    expect(task(page).get_by_label("Garder l'actuel")).to_be_checked()
    copy = tmp_path / "garde.pdf"
    task(page).get_by_label("Mot de passe des droits actuel").fill(OPEN_PW)
    press_write(page)
    choose_target(page, copy)
    written(page)
    back = reread(copy, tries=["faux", OPEN_PW])
    assert back["needs_pass"] is True, back
    assert back["tries"]["faux"] == 0, back
    assert back["tries"][OPEN_PW] & 2, back
