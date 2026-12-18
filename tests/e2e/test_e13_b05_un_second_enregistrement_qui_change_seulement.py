"""Step 13, defect B05: a second write that changes only the password stamps the watermark again.

Defect: after « Enregistrer avec ces réglages… » with a watermark, written over the open
file, the panel reads the written document again but keeps « Ajouter un filigrane »
checked with its settings. The user then changes only the opening password (« Nouveau »,
two fields, the button again): the file written carries the watermark twice on every page
(two superposed copies, the opacity doubled).

Expected (recipe, point 8: « Changer seulement le mot de passe ou les actions n'ajoute
aucun filigrane » ; point 10: after the write the panel reads the settings of the written
file): the second write, which changes only the password, leaves exactly one watermark on
each page; the box « Ajouter un filigrane » and its settings are emptied after a
successful write (a watermark is drawn only by the write where it is checked).
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e13_protection import WM_TEXT, reread, three_pages
from test_e13_protection_page import (OPEN_PW, choose_target, new_opening, open_doc, press_write, task,
                                      watermark, write_file, written)


class PreconditionError(Exception):
    pass


def test_changing_only_the_password_after_a_watermark_does_not_stamp_it_again(page, tmp_path, ui):
    path = write_file(tmp_path, three_pages())
    open_doc(page, ui, path)
    watermark(page, color="#c81e1e")
    press_write(page)
    choose_target(page, path)
    written(page)
    first = [t.count(WM_TEXT) for t in reread(path)["texts"]]
    if first != [1, 1, 1]:
        raise PreconditionError(f"the first write did not put one watermark per page: {first}")
    # the box and its settings are emptied by the successful write
    expect(task(page).get_by_label("Ajouter un filigrane")).not_to_be_checked()
    expect(task(page).locator(".prot-wm")).to_be_hidden()
    expect(task(page).get_by_label("Texte du filigrane")).to_have_value("CONFIDENTIEL")
    expect(task(page).locator("#protection-wm-color")).to_have_value("#808080")
    # the user now changes only the opening password, nothing else
    new_opening(page, OPEN_PW)
    press_write(page)
    choose_target(page, path)
    written(page)
    second = [t.count(WM_TEXT) for t in reread(path, OPEN_PW)["texts"]]
    assert second == [1, 1, 1], f"watermark copies per page after changing only the password: {second}"
