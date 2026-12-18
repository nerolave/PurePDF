"""Step 06, the protection in the page: points 12 to 17 of the recipe (B16 of step 01).

Since step 13 the gestures (protect, unprotect) live in the task « Protection »; the section
« Protection » of Structure only reads the state. Each test keeps what it verified at step 06,
the gesture made where the page now offers it. Since step 16 the two tests of point 17 (B16)
expect no question any more: « Enregistrer » keeps the protection as it is.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document
from fixtures import e06_pdfs
from test_e06_panneau_structure import answer_dialogs, open_path, panel

P = e06_pdfs
B16 = ("Ce PDF a été ouvert avec son mot de passe propriétaire. Après l'enregistrement, il "
       "s'ouvrira avec ce mot de passe\u00a0; l'ancien mot de passe d'ouverture ne l'ouvrira plus. Continuer\u00a0?")
UNSAVED = "Enregistrez d'abord vos modifications, puis réglez la protection."


def write(tmp_path, name: str, file: str | None = None):
    path = tmp_path / (file or f"{name}.pdf")
    path.write_bytes(P.CASES[name]())
    return path


def section(page):
    return panel(page).locator("section", has=page.get_by_role("heading", name="Protection"))


def task(page):
    return page.locator("#panel-protection")


def open_task(page, ui) -> None:
    ui.open_task(page, "Protection")
    expect(task(page).get_by_role("heading", name="Filigrane")).to_be_visible()


def type_passwords(page, first: str, second: str) -> None:
    task(page).get_by_label("Nouveau", exact=True).check()
    task(page).get_by_label("Nouveau mot de passe d'ouverture").fill(first)
    task(page).get_by_label("Confirmation du mot de passe d'ouverture").fill(second)


def press_write(page) -> None:
    task(page).get_by_role("button", name="Enregistrer avec ces réglages…").click()


def choose_target(page, path, expected=None) -> None:
    field = page.locator("#save-input")
    expect(field).to_be_visible()
    if expected is not None:
        expect(field).to_have_value(str(expected))
    field.fill(str(path))
    page.locator("#save-dialog").get_by_role("button", name="Valider").click()


def wait_dialogs(page, seen, count: int) -> None:
    """Wait until ``count`` dialogs were answered (the confirmation follows a request)."""
    for _ in range(200):
        if len(seen) >= count:
            return
        page.wait_for_timeout(25)
    raise AssertionError(f"{len(seen)} dialogs seen, {count} expected")


def change_title(page, title: str, ui=None) -> None:
    if ui is not None:
        ui.open_task(page, "Structure")
    panel(page).get_by_label("Titre", exact=True).fill(title)
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message.success").last).to_have_text("Métadonnées appliquées.")


def test_states_shown_without_any_password(page, tmp_path, ui):
    open_path(page, write(tmp_path, "plain"), ui=ui)
    ui.open_section(page, "Protection")
    expect(section(page)).to_contain_text("Non protégé.")
    open_path(page, write(tmp_path, "encrypted_distinct"), P.USER_PASSWORD, ui=ui)
    ui.open_section(page, "Protection")
    expect(section(page)).to_contain_text("Protégé par mot de passe (AES 256 bits).")
    expect(section(page)).to_contain_text("Mot de passe d'ouverture\u00a0: connu de l'application.")
    expect(section(page)).to_contain_text("Mot de passe des droits\u00a0: inconnu de l'application.")
    open_path(page, write(tmp_path, "encrypted_distinct", "o.pdf"), P.OWNER_PASSWORD, ui=ui)
    ui.open_section(page, "Protection")
    expect(section(page)).to_contain_text("Mot de passe d'ouverture\u00a0: inconnu de l'application.")
    expect(section(page)).to_contain_text("Mot de passe des droits\u00a0: connu de l'application.")
    html = page.content()
    assert P.USER_PASSWORD not in html and P.OWNER_PASSWORD not in html
    # step 13: no field in the section any more, the gestures are the task's
    assert section(page).locator("input").count() == 0
    expect(section(page)).to_contain_text("ouvrez « Protection » dans le rail")


@pytest.mark.parametrize("first,second,message", [
    ("abc", "abd", "Les deux saisies du mot de passe diffèrent."),
    ("x" * 41, "x" * 41, "Le mot de passe doit compter de 1 à 40 caractères"),
    ("éèà", "éèà", "Le mot de passe doit compter de 1 à 40 caractères"),
    ("", "", "Le mot de passe doit compter de 1 à 40 caractères"),
])
def test_bad_password_refused_without_effect(page, tmp_path, first, second, message, ui):
    path = write(tmp_path, "plain")
    data = path.read_bytes()
    open_path(page, path, ui=ui)
    open_task(page, ui)
    type_passwords(page, first, second)
    press_write(page)
    expect(page.locator(".message.error").last).to_contain_text(message)
    expect(page.locator("#save-dialog")).not_to_be_visible()
    assert path.read_bytes() == data and sorted(p.name for p in tmp_path.iterdir()) == ["plain.pdf"]


def test_protect_own_file_then_save_keeps_it(page, tmp_path, ui):
    path = write(tmp_path, "plain")
    open_path(page, path, ui=ui)
    open_task(page, ui)
    type_passwords(page, "Bon-mot 7", "Bon-mot 7")
    press_write(page)
    choose_target(page, path, expected=path)
    expect(page.locator(".message.success").last).to_contain_text("Réglages enregistrés")
    expect(task(page)).to_contain_text("Protégé par mot de passe (AES 256 bits)")
    expect(task(page).get_by_label("Nouveau mot de passe d'ouverture")).to_have_value("")
    with pymupdf.open(str(path)) as doc:
        assert doc.needs_pass and doc.authenticate("Bon-mot 7") == 6
    assert "Bon-mot 7" not in page.content()
    change_title(page, "Après protection", ui)
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    with pymupdf.open(str(path)) as doc:
        assert doc.needs_pass and doc.authenticate("Bon-mot 7") == 6
        assert doc.metadata["title"] == "Après protection"


def test_existing_target_needs_a_confirmation(page, tmp_path, ui):
    path = write(tmp_path, "plain")
    other = tmp_path / "autre.pdf"
    other.write_bytes(b"autre")
    open_path(page, path, ui=ui)
    open_task(page, ui)
    seen = answer_dialogs(page, accept=False)
    type_passwords(page, "abc", "abc")
    press_write(page)
    choose_target(page, other)
    expect(page.locator(".message.error").last).to_have_text("Ce fichier existe déjà.")
    assert len(seen) == 1 and "existe déjà" in seen[0]
    assert other.read_bytes() == b"autre"
    seen.accept = True
    type_passwords(page, "abc", "abc")
    press_write(page)
    choose_target(page, other)
    expect(page.locator(".message.success").last).to_contain_text("Réglages enregistrés")
    with pymupdf.open(str(other)) as doc:
        assert doc.needs_pass
    assert page.evaluate("Editor.state.doc.path") == str(other)


def test_unprotect(page, tmp_path, ui):
    path = write(tmp_path, "encrypted_same")
    open_path(page, path, P.SAME_PASSWORD, ui=ui)
    open_task(page, ui)
    target = tmp_path / "libre.pdf"
    task(page).get_by_label("Aucun", exact=True).check()
    # step 13, B02: removing a protection asks its current (here single) password
    task(page).get_by_label("Mot de passe des droits actuel").fill(P.SAME_PASSWORD)
    press_write(page)
    choose_target(page, target, expected=path)
    expect(page.locator(".message.success").last).to_contain_text("Réglages enregistrés")
    expect(task(page)).to_contain_text("Non protégé")
    with pymupdf.open(str(target)) as doc:
        assert not doc.needs_pass and doc.metadata["encryption"] is None


@pytest.mark.parametrize("case,password,message", [
    # step 13: the owner password is now asked in the task, then checked against the file;
    # a wrong one is refused by the engine once the target file is chosen (B07)
    ("encrypted_distinct", P.USER_PASSWORD, "Mot de passe des droits incorrect"),
    ("restricted", None, "Mot de passe des droits incorrect"),
    ("signed", None, "signature numérique"),
])
def test_refused_by_a_message(page, tmp_path, case, password, message, ui):
    path = write(tmp_path, case)
    data = path.read_bytes()
    target = tmp_path / "out.pdf"
    open_path(page, path, password, ui=ui)
    open_task(page, ui)

    def clear() -> None:
        page.locator(".message").evaluate_all("ms => ms.forEach(m => m.remove())")

    for opening in ("Nouveau", "Aucun"):
        if case == "signed":
            # refused before any choice of file, as at step 06
            press_write(page)
            expect(page.locator(".message.error").last).to_contain_text(message)
            expect(page.locator("#save-dialog")).not_to_be_visible()
            clear()
            continue
        if opening == "Nouveau":
            type_passwords(page, "abc", "abc")
        else:
            task(page).get_by_label("Aucun", exact=True).check()
        for name in ("Imprimer", "Copier le texte", "Modifier", "Annoter et remplir les formulaires"):
            task(page).get_by_label(name, exact=True).check()  # no new owner password asked
        # empty field: the panel refuses before any choice of file
        task(page).get_by_label("Mot de passe des droits actuel").fill("")
        press_write(page)
        expect(page.locator(".message.error").last).to_contain_text("mot de passe des droits actuel")
        expect(page.locator("#save-dialog")).not_to_be_visible()
        clear()
        # wrong owner password: the target is chosen, the engine refuses
        if opening == "Nouveau":
            type_passwords(page, "abc", "abc")
        task(page).get_by_label("Mot de passe des droits actuel").fill("pas-le-bon")
        press_write(page)
        choose_target(page, target)
        expect(page.locator(".message.error").last).to_contain_text(message)
        clear()
    assert path.read_bytes() == data and not target.exists()


def test_unsaved_changes_refused(page, tmp_path, ui):
    path = write(tmp_path, "plain")
    open_path(page, path, ui=ui)
    change_title(page, "Pas encore enregistré", ui)
    open_task(page, ui)
    type_passwords(page, "abc", "abc")
    press_write(page)
    expect(page.locator(".message.error").last).to_have_text(UNSAVED)
    expect(page.locator("#save-dialog")).not_to_be_visible()
    with pymupdf.open(str(path)) as doc:
        assert not doc.needs_pass


# ---- point 17: B16 --------------------------------------------------------------------------

def both_passwords_kept(path) -> None:
    """The two passwords of the original open the file written, each with its own rights."""
    with pymupdf.open(str(path)) as doc:
        assert doc.needs_pass and doc.authenticate(P.USER_PASSWORD) == 2
        assert doc.permissions & pymupdf.PDF_PERM_MODIFY == 0  # the opening password's rights
    with pymupdf.open(str(path)) as doc:
        assert doc.authenticate(P.OWNER_PASSWORD) == 4
    with pymupdf.open(str(path)) as doc:
        assert doc.authenticate("pas-le-bon") == 0


def test_b16_owner_opened_distinct_asks_before_save(page, tmp_path, ui):
    """Step 16 (decision of the human, 2026-11-16): the same scenario, a new answer. Opened by
    its owner password alone, the PDF is saved without the question of B16 (« Ce PDF a été
    ouvert avec son mot de passe propriétaire… ») and keeps its protection as it is: the opening
    password still opens it, the owner password still owns it (B15 closed)."""
    path = write(tmp_path, "encrypted_distinct")
    open_path(page, path, P.OWNER_PASSWORD, ui=ui)
    ui.open_section(page, "Protection")
    change_title(page, "Changé")
    seen = answer_dialogs(page, accept=False)
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert seen == [] and B16 not in page.content()
    assert not document.info()["modified"]
    both_passwords_kept(path)
    with pymupdf.open(str(path)) as doc:
        assert doc.authenticate(P.OWNER_PASSWORD) and doc.metadata["title"] == "Changé"


def test_b16_save_as_asks_too(page, tmp_path, ui):
    """Step 16: « Enregistrer sous » asks nothing either, and the copy keeps both passwords."""
    path = write(tmp_path, "encrypted_distinct")
    open_path(page, path, P.OWNER_PASSWORD, ui=ui)
    ui.open_section(page, "Protection")
    seen = answer_dialogs(page, accept=False)
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save-as").click()
    choose_target(page, tmp_path / "copie.pdf")
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert seen == [] and (tmp_path / "copie.pdf").exists()
    both_passwords_kept(tmp_path / "copie.pdf")


@pytest.mark.parametrize("case,password", [
    ("encrypted_same", P.SAME_PASSWORD),
    ("encrypted_distinct", P.USER_PASSWORD),
    ("plain", None),
])
def test_b16_no_confirmation_otherwise(page, tmp_path, case, password, ui):
    path = write(tmp_path, case)
    open_path(page, path, password, ui=ui)
    ui.open_section(page, "Protection")
    seen = answer_dialogs(page, accept=False)
    change_title(page, "Changé")
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert seen == []
    assert document.info()["modified"] is False
