"""Step 25, B35 (05/B02): two visible buttons named « Annuler » with « Corriger le scan » open.

The panel « Corriger le scan » holds « Annuler » (closes without change) while the bar
holds « Annuler » (undoes the reading or the previous correction). Recipe point 9: the
correction of 04/B04 of step 23 (core.js names the undo « Annuler la dernière
modification » while another visible button is named « Annuler ») covers it already;
this test shows it on the panel of the scan.

Expected: a single visible button named « Annuler » while the panel is open; the undo
gets its short name back once the panel is closed.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e05_corriger import activate, click_word, open_pdf, recognised, scan_page, tess  # noqa: F401


def test_scan_panel_shows_a_single_button_named_annuler(scan_page, ui, recognised):
    page = scan_page
    data = recognised["gray_png"]
    open_pdf(page, ui, "g.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "numéro")
    field = page.get_by_label("Texte corrigé")
    field.fill("ZZZZ")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Mot du scan corrigé.", timeout=30000)
    click_word(page, data, "Montant")
    undo = page.locator("#btn-undo")
    expect(undo).to_be_enabled()
    named = page.get_by_role("button", name="Annuler", exact=True)
    expect(named).to_have_count(1)
    expect(undo).to_have_accessible_name("Annuler la dernière modification")
    named.click()
    expect(field).to_be_hidden()
    expect(undo).to_have_accessible_name("Annuler")
