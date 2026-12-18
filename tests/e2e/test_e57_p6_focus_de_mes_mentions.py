"""Step 57, point 6 (defect B20 of step 48): opening « Mes mentions » by the keyboard, or letting
go of a mention by Échap, sent the focus to the head of the page.

Defect: the drawer of mentions.js put no focus anywhere at its opening (the button « Mes
mentions » it replaces was hidden), and every redraw of its list (a mention armed, then let go)
removed the button that had the focus: the focus fell to the body, and Tab went on from
« Nouvelle page vierge » of the top bar, a dozen keys away from the drawer.

Expected: opened by Entrée, the drawer takes the focus on its first entry; Entrée on a mention
arms it and the focus stays on it; Échap lets it go and the focus stays on that mention, the
button one comes from; « Retour » gives the focus back to « Mes mentions ».
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def test_keyboard_focus_stays_in_mes_mentions(page, ui):
    ui.open_bytes(page, "focus.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "focus.pdf", 3)
    ui.open_task(page, "Ajouter")
    opener = page.locator("#mm-open")
    opener.focus()
    page.keyboard.press("Enter")
    drawer = page.locator("#panel-slot")
    expect(page.locator("#panel-slot-title")).to_have_text("Mes mentions")
    date = drawer.get_by_role("button", name="Date du jour")
    expect(date).to_be_focused()

    page.keyboard.press("Enter")   # the mention armed
    expect(date).to_have_attribute("aria-pressed", "true")
    expect(date).to_be_focused()

    page.keyboard.press("Escape")   # let go
    expect(date).to_have_attribute("aria-pressed", "false")
    expect(date).to_be_focused()

    back = drawer.get_by_role("button", name="Retour à Ajouter")
    back.focus()
    page.keyboard.press("Enter")
    expect(opener).to_be_focused()
