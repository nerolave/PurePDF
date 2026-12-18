"""Step 65, B26 (recipe point 34, origin 58/B09): « 100 % » chosen keeps a zoom changed by hand for
the next document, and the view « Options » says it.

The behaviour is the one of step 58 (test_e58_ouverture.py holds it): the default « 100 % » is the
zoom a tab starts with and changes nothing, so a zoom changed by hand stays for the document opened
next in the same tab. The label « 100 % » let the user expect 100 %. The human chose on 2026-12-02
to keep the behaviour and to say it by a short text in the options: the line « Zoom à l'ouverture »
shows, visible and not only to a screen reader, that « 100 % » keeps the zoom changed by hand.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

SAID = "« 100 % » garde le zoom changé à la main"


def test_the_line_of_the_zoom_says_100_keeps_the_zoom_changed_by_hand(page):
    f.open_doc(page, f.words_pdf(), "a.pdf")
    assert page.evaluate("Editor.state.zoom") == 1
    page.locator("#btn-zoom-in").click()
    changed = page.evaluate("Editor.state.zoom")
    assert changed != 1
    page.evaluate("Editor.closeDocument()")
    f.open_doc(page, f.words_pdf(), "b.pdf")
    page.wait_for_function("Editor.state.doc && Editor.state.doc.name === 'b.pdf'")
    page.wait_for_timeout(300)
    assert page.evaluate("Editor.state.zoom") == changed   # the behaviour kept (step 58)
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    row = page.locator("#panel-slot #e59-zoom-row")
    expect(row).to_be_visible()
    shown = row.locator(".e59-now")
    expect(shown).to_have_text(SAID)
    box = shown.bounding_box()
    assert box and box["width"] > 20 and box["height"] > 5, f"the text is not seen: {box}"
