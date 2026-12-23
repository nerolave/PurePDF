"""Step 08, ergonomics pass of the closing: a signature field already signed still says « Signer ici ».

Defect: a click on the signature field of the page (recipe 08, point 22) opens
« Signature »; « Saisir son nom », « Valider », then « Valider » of the block, and
the page says « Signature ajoutée. ». The field of the page is still covered by
the same light blue button « Signer ici » (70 % opaque), the signature just
posed shows dimmed under it, and a new click on it opens the menu again, to
sign over the first signature. The screen says the opposite of what happened.

Expected: once the signature is posed in the frame of the field, the control
laid on that field no longer invites to sign (« Signer ici »): the page shows the
field as signed (another caption, no control, or any form that does not ask for
a signature already given).

Step 23 (recette 23, point 7): the same holds for a PDF that opens already signed, whether its
field carries a digital signature (/V) or a signature posed by this editor, saved, then the file
opened again: the engine says which field is signed, not the image of the page.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
from fixtures import e08_formulaires_pdfs as f

SIGNED_V = ("<< /Type /Sig /Filter /Adobe.PPKLite /SubFilter /adbe.pkcs7.detached "
            "/ByteRange [0 0 0 0] /Contents <00> >>")


def _digitally_signed_pdf() -> bytes:
    """The signature PDF whose signature field carries a value /V (a signature dictionary)."""
    doc = pymupdf.open(stream=f.signature_pdf(), filetype="pdf")
    (widget,) = [w for w in doc[0].widgets() if w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE]
    doc.xref_set_key(widget.xref, "V", SIGNED_V)
    data = doc.tobytes()
    doc.close()
    return data


def _sign_by_name(page, ui):
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: signature").click()
    dialog = ui.signature_tab(page, "Saisir son nom", opened=True)
    dialog.get_by_label("Nom", exact=True).fill("Jeanne Martin")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    page.locator(".e03-image").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")


def _captions(page):
    page.wait_for_function("document.querySelector('#form-layer .e08f-sig')")
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(500)
    return [c.inner_text().strip() for c in page.locator("#form-layer .e08f-sig").all()]


def test_a_pdf_opened_with_a_digitally_signed_field_does_not_say_signer_ici(page, ui):
    data = _digitally_signed_pdf()
    probe = pymupdf.open(stream=data, filetype="pdf")
    if not [w for w in probe[0].widgets() if w.is_signed]:
        raise RuntimeError("precondition: the field of the PDF made by the test is not signed")
    probe.close()
    ui.open_bytes(page, "signe.pdf", data)
    ui.wait_open(page, "signe.pdf", 1)
    captions = _captions(page)
    assert captions and "Signer ici" not in captions, f"a field signed (/V) says « Signer ici »: {captions}"
    page.locator("#form-layer .e08f-sig").first.click(force=True)
    page.wait_for_timeout(300)
    expect(page.get_by_role("dialog", name="Signature")).to_have_count(0)


def test_a_pdf_signed_here_saved_then_opened_again_does_not_say_signer_ici(page, ui, tmp_path):
    ui.open_bytes(page, "formulaire.pdf", f.signature_pdf())
    ui.wait_open(page, "formulaire.pdf", 1)
    page.wait_for_function("document.querySelector('#form-layer .e08f-sig')")
    _sign_by_name(page, ui)
    target = tmp_path / "signe-ici.pdf"
    T._save_as(page, target)
    ui.open_bytes(page, "signe-ici.pdf", target.read_bytes())
    ui.wait_open(page, "signe-ici.pdf", 1)
    if page.evaluate("Editor.state.doc.can_undo"):
        raise RuntimeError("precondition: the file is not freshly opened")
    captions = _captions(page)
    assert captions and "Signer ici" not in captions, (
        f"the field signed then saved says « Signer ici » once opened again: {captions}")


def _signed_of(data: bytes) -> bool:
    from app.engine import overlay

    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        (sig,) = overlay.other_widgets(doc)
        return sig["signed"]
    finally:
        doc.close()


def _with(build) -> bytes:
    doc = pymupdf.open(stream=f.signature_pdf(), filetype="pdf")
    build(doc[0])
    data = doc.tobytes()
    doc.close()
    return data


def test_the_engine_tells_a_signed_field_from_a_printed_form():
    """Signed: /V, an image in the field; not signed: empty, a printed caption or line in it."""
    png = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), False).tobytes("png")
    rect = pymupdf.Rect(50, 120, 250, 180)
    assert _signed_of(f.signature_pdf()) is False
    assert _signed_of(_digitally_signed_pdf()) is True
    assert _signed_of(_with(lambda p: p.insert_image(rect + (20, 10, -20, -10), stream=png))) is True
    assert _signed_of(_with(lambda p: p.insert_text((60, 150), "Signature du client", fontname="helv"))) is False
    assert _signed_of(_with(lambda p: p.draw_line((55, 170), (245, 170)))) is False
    # an image of the page beside the field, not in it
    assert _signed_of(_with(lambda p: p.insert_image(pymupdf.Rect(300, 120, 400, 180), stream=png))) is False


def test_an_empty_signature_field_still_says_signer_ici(page, ui):
    ui.open_bytes(page, "formulaire.pdf", f.signature_pdf())
    ui.wait_open(page, "formulaire.pdf", 1)
    assert _captions(page) == ["Signer ici"]


def test_a_signed_field_no_longer_says_signer_ici(page, ui):
    ui.open_bytes(page, "formulaire.pdf", f.signature_pdf())
    ui.wait_open(page, "formulaire.pdf", 1)
    page.wait_for_function("document.querySelector('#form-layer .e08f-sig')")
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    field = page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: signature")
    expect(field).to_have_text("Signer ici")   # precondition: the field before signing
    field.click()
    dialog = ui.signature_tab(page, "Saisir son nom", opened=True)
    dialog.get_by_label("Nom", exact=True).fill("Jeanne Martin")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    page.locator(".e03-image").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    # precondition: the signature is written (block closed, one operation to undo)
    page.wait_for_function("!document.querySelector('.e03-image') && Editor.state.doc.can_undo")
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(500)
    controls = page.locator("#form-layer .e08f-sig")
    captions = [c.inner_text().strip() for c in controls.all()]
    assert "Signer ici" not in captions, (
        f"the signed field is still covered by « Signer ici »: {captions}")

    # step 23: a click on the signed field asks no second signature; an undo gives the
    # field its invitation back
    controls.first.click(force=True)
    page.wait_for_timeout(300)
    expect(page.get_by_role("dialog", name="Signature")).to_have_count(0)
    page.locator("#btn-undo").click()
    expect(page.locator("#form-layer .e08f-sig")).to_have_text("Signer ici")
