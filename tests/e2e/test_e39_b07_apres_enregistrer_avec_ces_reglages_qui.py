"""Step 39, closing ergonomics pass (tour 3): after « Enregistrer avec ces réglages… » of the
task Protection forbids to fill the forms, « Préparer » shows its bar of types, as for an
editable form, while the fields of the protected file are read.

Since the fixes of B01, B03 and B04 (``sync`` of ``app/static/formprep.js``), a revision that
comes while the task Formulaire is not shown keeps « what describes the document » of the
former reply (``editable``, ``reason``, ``xfa``); only the opening of another document drops it
(B05, ``Editor.on("open")``). The write of Protection is not such an opening: the file written
becomes the open document through ``Editor.refresh()``, a new revision of the « same » document.
But that revision changes exactly what was kept: the permissions now forbid « Annoter et
remplir les formulaires », so the form is no longer editable (``formprep_protected``). The task
Formulaire is never shown during that write (it is the task Protection that writes). Shown
again, « Préparer » offers its bar of types (Texte, Case à cocher...) for a protected file,
until the read answers and replaces it by the note « La protection de ce PDF interdit... ».
At commit 1dab332 the read went at the write, so « Préparer » shown afterwards gave the note.

Expected (recipe, point 6 with point 4: shown, the panel shows the state of the current
revision, never that of a former revision): while the fields of the protected file are read,
no bar of types. The read is held by the test so that the window can be seen.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

HOLD = """() => {
  const fetch0 = window.fetch;
  window.__hold = new Promise((r) => { window.__release = r; });
  window.fetch = function (input, init) {
    const url = String((input && input.url) || input);
    const reply = fetch0.apply(this, arguments);
    return /\\/api\\/formprep\\/fields(\\?|$)/.test(url) ? reply.then((r) => window.__hold.then(() => r)) : reply;
  };
}"""

OWNER_PW = "Droits-e39-t3"


def _form(path) -> None:
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.insert_text((72, 100), "Formulaire à protéger", fontsize=14)
    for i, name in enumerate(("Nom", "Ville")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(72, 200 + 40 * i, 300, 224 + 40 * i)
        p.add_widget(w)
    doc.save(str(path))
    doc.close()


def test_preparer_offers_no_type_for_a_file_just_protected(page, ui, tmp_path):
    source, target = tmp_path / "formulaire.pdf", tmp_path / "protege.pdf"
    _form(source)
    side = page.locator("#side")
    types = page.locator('[role=toolbar][aria-label="Types de champ"]')
    note = page.locator(".e29-prep p[role=note]")
    prot = page.locator("#panel-protection")

    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(source))
    ui.wait_open(page, "formulaire.pdf", 1)
    # precondition: the form is editable, « Préparer » shows its bar of types
    ui.open_task(page, "Formulaire")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(types).to_be_visible()
    side.get_by_role("button", name="Remplir", exact=True).click()

    # the task Protection forbids to fill the forms and writes the file, which becomes the open one
    ui.open_task(page, "Protection")
    expect(prot.get_by_role("heading", name="Filigrane")).to_be_visible()
    prot.get_by_label("Annoter et remplir les formulaires", exact=True).uncheck()
    prot.get_by_label("Mot de passe des droits", exact=True).fill(OWNER_PW)
    prot.get_by_label("Confirmation du mot de passe des droits").fill(OWNER_PW)
    prot.get_by_role("button", name="Enregistrer avec ces réglages…").click()
    page.locator("#save-input").fill(str(target))
    page.locator("#save-dialog").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Réglages enregistrés")
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")
    # precondition read apart from the panel: the engine says the open form cannot be prepared
    reply = page.evaluate("Editor.api('/api/formprep/fields')")
    assert reply["editable"] is False and reply["reason"] == "formprep_protected", reply

    page.evaluate(HOLD)
    ui.open_task(page, "Formulaire")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator("#app-frame")).to_have_attribute("data-formulaire", "preparer")
    page.wait_for_timeout(400)
    bar_while_read = types.is_visible()
    page.locator("#panel-form").screenshot(path=(
        "tmp/boucle/editeur-pdf-39/"
        "t3-ergonomie/preparer_apres_protection.png"))
    page.evaluate("() => window.__release()")
    expect(note).to_contain_text("La protection de ce PDF interdit")
    expect(types).to_be_hidden()
    assert not bar_while_read, (
        "while the fields of protege.pdf (protected: formprep_protected) were read, « Préparer » "
        "offered its bar of types, kept from the revision before the write of Protection")
