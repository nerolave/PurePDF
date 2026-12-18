"""Step 13, defect B02: changing or removing an existing protection must always ask the
current owner password.

Defect: the engine (``write_settings``) and the panel asked the current owner password
only when the application did not know it (``owner_password_needed``): a PDF opened by
its single password, by its owner password, or protected in the application a moment
before, lost its protection on « Enregistrer avec ces réglages… » without any password.

Expected (recipe 13, point 1, to the letter): changing or removing an existing protection
(an opening password or restrictions only) always asks the current owner password, or the
single password when both are the same, checked once against the file on the disk, even
when the application knows it already; missing or wrong, nothing is written and the panel
says so. Setting a protection on a document without one asks nothing more.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e06_pdfs as P
from test_e06_protection import choose_target
from test_e13_protection import reread, three_pages
from test_e13_protection_page import (OPEN_PW, OWNER_PW, new_opening, open_doc, owner_password,
                                      press_write, task, write_file, written)

ACTIONS = ("Imprimer", "Copier le texte", "Modifier", "Annoter et remplir les formulaires")


def prepare(page, ui, tmp_path, case):
    """Open a protected document as the case says; return its path and the right password."""
    if case == "single-password":
        path = write_file(tmp_path, P.encrypted_same_pdf())
        open_doc(page, ui, path, P.SAME_PASSWORD)
        return path, P.SAME_PASSWORD
    if case == "opened-by-owner":
        path = write_file(tmp_path, P.encrypted_distinct_pdf())
        open_doc(page, ui, path, P.OWNER_PASSWORD)
        return path, P.OWNER_PASSWORD
    # protected in the application a moment before: both passwords known to it
    path = write_file(tmp_path, three_pages())
    open_doc(page, ui, path)
    expect(task(page).get_by_label("Mot de passe des droits actuel")).to_have_count(0)
    new_opening(page, OPEN_PW)
    task(page).get_by_label("Imprimer", exact=True).uncheck()
    owner_password(page, OWNER_PW)
    press_write(page)
    choose_target(page, path)
    written(page)
    # the panel has read the written file again: protected now
    expect(task(page)).to_contain_text("Protégé par mot de passe")
    return path, OWNER_PW


def remove_everything(page) -> None:
    task(page).get_by_label("Aucun", exact=True).check()
    for name in ACTIONS:
        task(page).get_by_label(name, exact=True).check()


@pytest.mark.parametrize("case", ["single-password", "opened-by-owner", "protected-in-the-app"])
def test_removing_a_known_protection_asks_the_current_owner_password(page, tmp_path, ui, case):
    path, right = prepare(page, ui, tmp_path, case)
    data = path.read_bytes()
    # missing: the panel says so before any choice of file
    remove_everything(page)
    expect(task(page).get_by_label("Mot de passe des droits actuel")).to_be_visible()
    press_write(page)
    expect(page.locator(".message.error").last).to_contain_text("mot de passe des droits actuel")
    expect(page.locator("#save-dialog")).not_to_be_visible()
    assert path.read_bytes() == data
    # wrong: refused by the engine against the file, nothing written
    remove_everything(page)
    task(page).get_by_label("Mot de passe des droits actuel").fill("pas-le-bon")
    press_write(page)
    choose_target(page, path)
    expect(page.locator(".message.error").last).to_contain_text("Mot de passe des droits incorrect")
    assert path.read_bytes() == data
    # right: written without protection
    remove_everything(page)
    task(page).get_by_label("Mot de passe des droits actuel").fill(right)
    press_write(page)
    choose_target(page, path)
    written(page)
    back = reread(path)
    assert back["needs_pass"] is False and back["encryption"] is None


def test_the_engine_refuses_without_the_current_owner_password(tmp_path):
    from app.engine import document, structure

    path = tmp_path / "same.pdf"
    path.write_bytes(P.encrypted_same_pdf())
    document.open_path(str(path), password=P.SAME_PASSWORD, discard=True)
    data = path.read_bytes()
    body = {"opening": {"mode": "none"},
            "permissions": {"print": True, "copy": True, "modify": True, "annotate": True}}
    for given, code in ((None, "structure_owner_password_required"),
                        ("faux", "structure_wrong_owner_password")):
        with pytest.raises(document.DocumentError) as err:
            structure.write_settings({**body, "current_owner_password": given}, str(path), False,
                                     document.info()["revision"])
        assert err.value.code == code
        assert path.read_bytes() == data
    structure.write_settings({**body, "current_owner_password": P.SAME_PASSWORD}, str(path), False,
                             document.info()["revision"])
    assert reread(path)["needs_pass"] is False
