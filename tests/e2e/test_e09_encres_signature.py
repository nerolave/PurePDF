"""Step 09, recipe point 10 (defect B24): the three inks of the Signature window reach the PDF.

The window shows, after « Couleur », the three discs of the mock-up (B.html .sws: #111, #1b2f6b,
#2457c5), #1b2f6b chosen first; one click chooses an ink, ringed and pressed. A name typed with
each ink, posed and written by « Enregistrer sous », is read back by pymupdf in that exact colour:
the ink sent to the engine is a real #rrggbb colour, not the short form of the CSS variable.
The colour field of step 08 stays after the discs (accessible name « Couleur »), for any other ink.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs

INKS = [("Encre noire", 0x111111, "Jeanne Noir"), ("Encre bleu nuit", 0x1B2F6B, "Jeanne Nuit"),
        ("Encre bleue", 0x2457C5, "Jeanne Bleu")]


def test_each_ink_of_the_window_is_written_in_its_colour(page, ui, tmp_path):
    ui.open_bytes(page, "encres.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "encres.pdf", 3)
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    for i, (ink, _rgb, name) in enumerate(INKS):
        dialog = ui.signature_tab(page, "Saisir son nom")
        discs = dialog.get_by_role("button", name="Encre ")
        expect(discs).to_have_count(3)
        if i == 0:
            # the ink chosen first is the one of the mock-up
            expect(dialog.get_by_role("button", name="Encre bleu nuit")).to_have_attribute("aria-pressed", "true")
        disc = dialog.get_by_role("button", name=ink, exact=True)
        disc.click()
        expect(disc).to_have_attribute("aria-pressed", "true")
        expect(disc).to_have_class("swatch is-on")
        # one ink chosen in the frame of the signature; the date has its own (step 96)
        assert dialog.get_by_role("region", name="Ma signature").locator(".swatch.is-on").count() == 1
        expect(dialog.get_by_label("Couleur", exact=True)).not_to_have_class("is-on")
        dialog.get_by_label("Nom", exact=True).fill(name)
        dialog.get_by_role("button", name="Poser la signature seule").click()
        expect(dialog).to_have_count(0)
        page.locator(".e03-image").get_by_role("button", name="Valider").click()
        expect(page.locator(".e03-image")).to_have_count(0)
        expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    target = tmp_path / "encres.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    p = pymupdf.open(target)[0]
    spans = [s for b in p.get_text("dict")["blocks"] for line in b.get("lines", []) for s in line["spans"]]
    for ink, rgb, name in INKS:
        found = [s["color"] for s in spans if name.split()[1] in s["text"]]
        assert found and found[0] == rgb, f"{ink}: {name} read back in {found and hex(found[0])}, expected {hex(rgb)}"
