"""Step 82, ergonomics pass of round 1: the blue tint of a signature field stays when the aids are hidden.

Recipe 82, point 1: the button « Aides visuelles » hides at once the visual aids, among them « la
teinte des champs de formulaire »; the guide says the button hides « la teinte bleue des champs de
formulaire ». A signature field of the PDF is a form field: aids shown, the editor lays on it the
light blue of the form fields (rgba(220, 233, 252, 0.7)). Expected: once the button has hidden the
aids, the signature field no longer wears that blue tint, as the text fields and the check boxes no
longer wear theirs. Observed: its border goes, its blue background stays.
"""
from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as F
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

BACK = "() => getComputedStyle(document.querySelector('#form-layer .e08f-sig')).backgroundColor"
TINT_RGB = "220, 233, 252"


def test_hiding_the_aids_removes_the_blue_tint_of_a_signature_field(page, ui):
    ui.open_bytes(page, "signature.pdf", F.signature_pdf())
    ui.wait_open(page, "signature.pdf", 1)
    signature = page.locator("#form-layer .e08f-sig")
    expect(signature).to_have_count(1)
    expect(signature).to_have_text("Signer ici")
    page.mouse.move(5, 5)   # no hover on the field
    # precondition: aids shown, the field wears the blue of the form fields
    assert page.evaluate("document.documentElement.dataset.aides") == "on"
    shown = page.evaluate(BACK)
    assert TINT_RGB in shown, shown

    page.locator("#zoom-pill").get_by_role("button", name="Aides visuelles", exact=True).click()
    page.wait_for_function("() => document.documentElement.dataset.aides === 'off'")
    expect(page.locator("#zoom-pill").get_by_role("button", name="Aides visuelles", exact=True)).to_have_attribute(
        "aria-pressed", "false")
    hidden = page.evaluate(BACK)
    assert TINT_RGB not in hidden, (
        f"aids hidden, the signature field still wears the blue tint of the form fields: {hidden}")
