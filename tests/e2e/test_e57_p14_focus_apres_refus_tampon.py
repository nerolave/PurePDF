"""Step 57, point 14 (defect B13 of step 53): after a refusal of the pose by the keyboard, the
focus left the window « Numéros et tampons » for the body of the page. « Valider », which had the
focus, is disabled during the request (working(true) of tampons.js), so the focus fell on <body>
and the next Tab started again from the close button.

Expected: the focus stays in the window after a refusal; here, a text left empty, on the field to
correct, « Texte ».
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

REFUSAL = "Écrivez le texte du tampon, sur une seule ligne, en 200 caractères au plus."


def test_after_a_refused_pose_the_focus_is_on_the_field_to_correct(page, ui):
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Contenu").select_option(label="Texte libre")
    ok = dialog.get_by_role("button", name="Valider", exact=True)
    ok.focus()
    expect(ok).to_be_focused()
    with page.expect_response(lambda r: r.url.endswith("/api/tampons/stamp")):
        page.keyboard.press("Enter")
    expect(dialog.locator("#tampons-error")).to_have_text(REFUSAL)
    expect(dialog).to_be_visible()
    expect(ok).to_be_enabled()
    active = page.evaluate("() => document.activeElement.tagName + '#' + document.activeElement.id")
    assert page.evaluate("() => !!document.activeElement.closest('#tampons-dialog')"), \
        f"focus on {active}, outside the window"
    expect(dialog.locator("#tampons-text")).to_be_focused()
