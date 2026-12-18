"""Defect (validator, ergonomics pass, round 1): "Enregistrer" on a signed PDF that has
NOT been modified rewrites the original file entirely, without any confirmation.

A full rewrite (garbage collection, deflate) moves every byte covered by the
/ByteRange of a digital signature: the signature of the original file becomes
invalid although the user changed nothing. The banner only warns that a
*modification* invalidates the signature; here nothing was modified, the
"modifié" mark is hidden, and a reflex Ctrl+S or click destroys the signature.

Expected: with no modification, "Enregistrer" leaves the signed file byte for byte
identical, or asks for a confirmation before rewriting it (recipe points 9 and 13:
the signed document is not altered behind the user's back).
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs


def test_save_unmodified_signed_pdf_keeps_file(page, ui, tmp_path):
    target = tmp_path / "contrat_signe.pdf"
    original = e01_pdfs.signed_pdf()
    target.write_bytes(original)
    dialogs = []

    def on_dialog(d):
        dialogs.append(d.message)
        d.dismiss()

    page.on("dialog", on_dialog)
    page.evaluate("p => Editor._openPath(p)", str(target))
    ui.wait_open(page, "contrat_signe.pdf", 1)
    # Preconditions: the warning is shown, and nothing is modified.
    expect(page.locator("#signature-warning")).to_be_visible()
    expect(page.locator("#doc-modified")).to_be_hidden()

    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    page.wait_for_timeout(1500)

    assert dialogs or target.read_bytes() == original, (
        "the unmodified signed PDF was rewritten without confirmation "
        f"({len(original)} bytes before, {len(target.read_bytes())} after)")
