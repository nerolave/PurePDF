"""Step 13, defect B07: the kept test ``test_e06_protection.py::test_refused_by_a_message``
was weakened.

Defect: at 201d111 the kept test chose a target file and expected a refusal of the engine
for ``encrypted_distinct`` and ``restricted``; at 87d27b1 it typed no owner password and only
judged the empty field message of the panel (``protection.js``), so an engine that accepts
any owner password passed it.

Expected (recipe 13, point 1): for ``restricted`` (restrictions only) and for
``encrypted_distinct`` opened by its opening password, a wrong owner password typed (for
``encrypted_distinct`` the opening password too), then the target file chosen: the panel says
the refusal of the engine (« Mot de passe des droits incorrect »), no target file is written
and the original is unchanged to the byte.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e06_pdfs as P
from test_e06_protection import choose_target, open_task, press_write, task, type_passwords, write
from test_e06_panneau_structure import open_path

ACTIONS = ("Imprimer", "Copier le texte", "Modifier", "Annoter et remplir les formulaires")
REFUSAL = "Mot de passe des droits incorrect"


@pytest.mark.parametrize("case,password,wrong", [
    ("restricted", None, "pas-le-bon"),
    ("encrypted_distinct", P.USER_PASSWORD, "pas-le-bon"),
    ("encrypted_distinct", P.USER_PASSWORD, P.USER_PASSWORD),
])
def test_a_wrong_owner_password_is_refused_by_the_engine(page, tmp_path, ui, case, password, wrong):
    path = write(tmp_path, case)
    data = path.read_bytes()
    target = tmp_path / "out.pdf"
    open_path(page, path, password, ui=ui)
    open_task(page, ui)
    for opening in ("Nouveau", "Aucun"):
        if opening == "Nouveau":
            type_passwords(page, "abc", "abc")
        else:
            task(page).get_by_label("Aucun", exact=True).check()
        for name in ACTIONS:  # all allowed: no new owner password asked by the panel
            task(page).get_by_label(name, exact=True).check()
        task(page).get_by_label("Mot de passe des droits actuel").fill(wrong)
        press_write(page)
        choose_target(page, target)
        expect(page.locator(".message.error").last).to_contain_text(REFUSAL)
        assert not target.exists(), f"{opening}: a target file was written"
        assert path.read_bytes() == data, f"{opening}: the original changed"
        page.locator(".message").evaluate_all("ms => ms.forEach(m => m.remove())")
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name]
