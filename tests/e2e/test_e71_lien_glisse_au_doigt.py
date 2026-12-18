"""Step 71, B01 category: a touch told to the page and taken by no module owes it its mouseup.

Recipe: .claude/conv/editeur-pdf/recettes/71.md, point 7. liens.js arms on the mousedown of a link
without cancelling it and follows the link on the mouseup near the press. A finger slide that
starts on a link scrolls the page: the bridge gives the mouseup where the finger went, so the link
is not followed and nothing stays armed for the mouse; a tap on the same link still opens it.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e71_glisser_au_doigt import finger_page, open_doc, slide, tap  # noqa: F401

URI = "https://exemple.org/doigt"
ASK = "Ouvrir cette adresse ?"
TOP = "document.getElementById('viewer').scrollTop"


def _settle(page) -> None:
    """Until the scroll of the page rests: a tap during a fling only stops it, and makes no tap."""
    page.wait_for_function(f"new Promise(r => {{ const a = {TOP}; setTimeout(() => r({TOP} === a), 250); }})")


def _link_pdf() -> bytes:
    doc = pymupdf.open()
    for i in range(4):
        page = doc.new_page()
        page.insert_text((72, 100), f"Feuille {i + 1}", fontsize=20)
    doc[0].insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 400, 400, 520), "uri": URI})
    return doc.tobytes()


def test_a_tap_opens_a_link_and_a_finger_slide_from_it_scrolls_and_follows_nothing(finger_page, ui):
    page = finger_page
    open_doc(page, ui, _link_pdf(), "lien.pdf", 4)
    img = page.locator("#page-image").bounding_box()
    s = img["width"] / 595
    on_link = (img["x"] + 200 * s, img["y"] + 460 * s)
    dialog = page.get_by_role("dialog", name=ASK)

    # a tap on the link keeps its effect (first: a tap just after a scroll may only stop it)
    tap(page, *on_link)
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text(URI)
    dialog.get_by_role("button", name="Annuler").click()
    expect(page.locator("dialog[open]")).to_have_count(0)
    _settle(page)

    top = page.evaluate(TOP)
    slide(page, on_link, (on_link[0], on_link[1] - 200))
    _settle(page)
    assert page.evaluate(TOP) > top, "the slide did not scroll"
    page.wait_for_timeout(1200)   # past the wait of the bridge for a tap of the browser
    expect(page.locator("dialog[open]")).to_have_count(0)

    # the mouse then clicks off the link: nothing left armed by the finger follows the link
    page.mouse.click(img["x"] + 20, img["y"] + 20)
    page.wait_for_timeout(300)
    expect(page.locator("dialog[open]")).to_have_count(0)
