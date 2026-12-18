"""Défaut : un PDF déposé (glisser-déposer) pendant une saisie fait écrire ce texte dans l'autre document.

Recette 03, point 13 (la valeur saisie s'écrit dans le champ saisi) ; propriété 6 du passage de
sécurité (un champ ne s'écrit que s'il est celui du document ouvert ; un identifiant d'un autre
document est refusé sans écrire aucun autre champ).

Geste : dans formulaire-a.pdf, on tape « Jeanne Martin » dans le champ « nom » du panneau Formulaire,
puis, le curseur encore dans le champ, on dépose formulaire-b.pdf sur la fenêtre. Le dépôt n'est pas
retenu par l'attente d'écriture du panneau (seuls les boutons et raccourcis le sont) : a.pdf, jamais
modifié, se ferme sans question et perd la saisie ; le panneau reconstruit pour b.pdf reporte le texte
en attente sur le contrôle de même clé ``page:xref``, qui dans b.pdf est le champ « iban », et le
premier Tab l'y écrit (POST /api/overlay/field accepte l'xref seul, sans lien au document).

Attendu : rien n'est écrit dans b.pdf (son champ « iban » reste vide, rien à annuler), quelle que
soit l'issue choisie pour a.pdf (saisie écrite puis question, ou saisie abandonnée).
"""

from __future__ import annotations

import base64

import httpx
import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs


def _form_b() -> bytes:
    """The same form with its text field "nom" renamed "iban": same objects, same xrefs."""
    doc = pymupdf.open(stream=e03_pdfs.form_pdf(), filetype="pdf")
    widget = next(w for w in doc[0].widgets() if w.field_name == "nom")
    kind, parent = doc.xref_get_key(widget.xref, "Parent")
    # The fixture keeps the field name (T) on the parent field of the widget.
    doc.xref_set_key(int(parent.split()[0]) if kind == "xref" else widget.xref, "T", "(iban)")
    data = doc.tobytes()
    doc.close()
    return data


def _xref(data: bytes, name: str) -> int:
    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        return next(w.xref for w in doc[0].widgets() if w.field_name == name)
    finally:
        doc.close()


DROP = """(b64) => {
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const dt = new DataTransfer();
  dt.items.add(new File([bytes], "formulaire-b.pdf", { type: "application/pdf" }));
  document.getElementById("viewer").dispatchEvent(
    new DragEvent("drop", { dataTransfer: dt, bubbles: true, cancelable: true }));
}"""


def test_dropping_another_pdf_while_typing_writes_nothing_into_it(page, server, ui):
    form_a, form_b = e03_pdfs.form_pdf(), _form_b()
    # Precondition: in b.pdf, the field of the same xref as "nom" of a.pdf is another field, "iban".
    xref = _xref(form_a, "nom")
    assert _xref(form_b, "iban") == xref
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))

    ui.open_bytes(page, "formulaire-a.pdf", form_a)
    ui.wait_open(page, "formulaire-a.pdf", 2)
    ui.open_task(page, "Formulaire")
    panel = page.locator("#panel-form")
    panel.get_by_label("nom").click()
    page.keyboard.type("Jeanne Martin")
    expect(panel.get_by_label("nom")).to_have_value("Jeanne Martin")

    page.evaluate(DROP, base64.b64encode(form_b).decode("ascii"))
    # Either b.pdf opens, or a question about the changes of a.pdf is asked (and dismissed here).
    for _ in range(100):
        if dialogs or page.locator("#doc-name").text_content() == "formulaire-b.pdf":
            break
        page.wait_for_timeout(100)
    if dialogs:
        return  # a.pdf kept its typed value and b.pdf was never opened: nothing to check in b.pdf
    expect(panel.get_by_label("iban")).to_be_visible()
    page.keyboard.press("Tab")
    page.wait_for_timeout(1000)

    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        info = client.get("/api/document").json()
        fields = client.get("/api/overlay/fields").json()["fields"]
    iban = next(f for f in fields if f["page"] == 0 and f["xref"] == xref)
    assert info["name"] == "formulaire-b.pdf"
    assert iban["value"] == "" and info["can_undo"] is False, \
        f"b.pdf field {iban['name']!r} now holds {iban['value']!r} (typed for a.pdf), undo: {info['undo_label']!r}"
