"""Step 57, point 2 (defect B04 of step 48): a mention typed while the previous one was being
saved was wiped from the field.

Defect: mentions.js add() emptied the field « Nouvelle mention » when the answer of the server
came back, whatever the field held then: the text typed in the meantime was lost.

Expected: the text typed during the save of the previous mention stays in the field, and the
previous mention is in the list.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def test_text_typed_during_the_save_stays_in_the_field(page, ui):
    ui.open_bytes(page, "mentions.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "mentions.pdf", 3)
    ui.open_task(page, "Ajouter")
    page.locator("#side").get_by_role("button", name="Mes mentions", exact=True).click()
    drawer = page.locator("#panel-slot")
    field = drawer.get_by_label("Nouvelle mention")

    held = []   # the POST of the first mention, held until the second one is typed
    page.route("**/api/mentions", lambda route: held.append(route) if route.request.method == "POST"
               else route.continue_())
    field.fill("Lu et approuvé")
    field.press("Enter")
    for _ in range(100):   # polled: the request reaches the route (events pumped by the wait)
        if held:
            break
        page.wait_for_timeout(50)
    assert held, "precondition: the save of the first mention is in flight"
    field.fill("Bon pour accord")
    held[0].continue_()

    expect(drawer.get_by_role("button", name="Lu et approuvé", exact=True)).to_be_visible()
    expect(field).to_have_value("Bon pour accord")
