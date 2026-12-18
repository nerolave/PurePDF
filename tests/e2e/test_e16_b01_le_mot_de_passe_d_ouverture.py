"""Step 16, defect: the opening password stays in the DOM of the page after the opening.

Defect: ``askPassword`` (``app/static/core.js``) empties ``#password-input`` only before it
asks, never after: once the protected PDF is open, the password typed stays as the ``value``
of the hidden input ``#password-input``, and it is still there after another document (without
password) has been opened. Any script of the page reads it from the DOM.
Expected (prompt of the security pass, property 3; recipe 16, point 7: the password is kept
in the memory of the engine only and forgotten when another document is opened): no element
of the DOM holds the password once the document is open, and after another document is
opened.

Step 20 (recette point 9) closes the category: every password field of the page is emptied
as soon as its value is read. The tests below add a password refused then the question given
up, and the password of a protected source inserted (« Insérer un PDF », pages.js).
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

OPEN_PW = "Ouv3rt-Dom16"
OWNER_PW = "Dr0its-Dom16"


class Precondition(Exception):
    """The setting of the test did not happen (not the defect)."""


def _protected(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Contrat", fontsize=14)
    path = tmp_path / "contrat.pdf"
    path.write_bytes(doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=OPEN_PW,
                                 owner_pw=OWNER_PW, permissions=pymupdf.PDF_PERM_PRINT))
    doc.close()
    return path


def _plain(tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    path = tmp_path / "autre.pdf"
    doc.save(str(path))
    doc.close()
    return path


def _open(page, path, password=None):
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    if password is not None:
        page.locator("#password-input").fill(password)
        page.get_by_role("button", name="Ouvrir le document").click()
    page.wait_for_function("p => Editor.state.doc && Editor.state.doc.path === p", arg=str(path))


_VALUES = "() => Array.from(document.querySelectorAll('input, textarea, .e27-input')).map(e => e.value)"


def test_password_not_left_in_the_dom(page, tmp_path):
    protected, plain = _protected(tmp_path), _plain(tmp_path)
    _open(page, protected, OPEN_PW)
    if page.evaluate("Editor.state.doc.path") != str(protected):
        raise Precondition("the protected PDF did not open")
    expect(page.locator("#password-dialog")).to_be_hidden()
    after_open = [v for v in page.evaluate(_VALUES) if OPEN_PW in v]
    _open(page, plain)
    if page.evaluate("Editor.state.doc.path") != str(plain):
        raise Precondition("the second PDF did not open")
    after_other = [v for v in page.evaluate(_VALUES) if OPEN_PW in v]
    field = page.evaluate("document.getElementById('password-input').value")
    assert after_open == [] and after_other == [], (
        f"password still held by an input of the DOM: after the opening {len(after_open)}, "
        f"after another document {len(after_other)}; #password-input.value == {field!r}")


def test_password_refused_then_given_up_is_not_left_in_the_dom(page, tmp_path):
    protected = _protected(tmp_path)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(protected))
    page.locator("#password-input").fill("Faux-Dom16")
    page.get_by_role("button", name="Ouvrir le document").click()
    expect(page.locator("#password-error")).to_be_visible()  # the decor: refused, asked again
    held = [v for v in page.evaluate(_VALUES) if "Faux-Dom16" in v]
    page.locator("#password-input").fill(OPEN_PW)
    page.keyboard.press("Escape")  # the question given up: nothing opens
    expect(page.locator("#password-dialog")).to_be_hidden()
    assert page.evaluate("window.__opened") is not None
    page.wait_for_function("window.__opened.then(v => (window.__result = v, true))")
    assert page.evaluate("window.__result") is False and page.evaluate("Editor.state.doc") is None
    given_up = [v for v in page.evaluate(_VALUES) if OPEN_PW in v]
    assert held == [] and given_up == [], (
        f"password kept by an input of the DOM: after the refusal {len(held)}, "
        f"after giving up {len(given_up)}")


def test_password_of_an_inserted_source_is_not_left_in_the_dom(page, tmp_path):
    from fixtures import e02_pdfs as f

    f.open_doc(page, f.words_pdf())
    f.pick(page, "Insérer un PDF", [("secret.pdf", f.encrypted_source_pdf(), "application/pdf")])
    expect(page.get_by_role("dialog", name="PDF protégé")).to_be_visible()
    page.get_by_label("Mot de passe du PDF").fill("faux-source")
    page.get_by_role("button", name="Valider le mot de passe").click()
    f.wait_message(page, "warning", "Mot de passe incorrect pour « secret.pdf »")
    refused = [v for v in page.evaluate(_VALUES) if "faux-source" in v]
    page.get_by_label("Mot de passe du PDF").fill(f.PASSWORD)
    page.get_by_role("button", name="Valider le mot de passe").click()
    f.wait_message(page, "success", "2 pages insérées")
    inserted = [v for v in page.evaluate(_VALUES) if f.PASSWORD in v]
    assert refused == [] and inserted == [], (
        f"password of the source kept by an input of the DOM: after the refusal {len(refused)}, "
        f"after the insertion {len(inserted)}")
