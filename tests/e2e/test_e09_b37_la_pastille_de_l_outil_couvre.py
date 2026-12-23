"""The pill of the tool covers the top of the page, which cannot be scrolled out from under it.

Recette 09, point 8 (a pill at the top of the page announces the tool that waits for a
gesture on the page) and the risk written in the notes of the mock-up (notes.md: « Les
pastilles flottent sur la page : celle du zoom couvre une ligne en bas, celle de l'outil la
marge du haut. La page défile dessous ; à vérifier sur un PDF sans marge. »). The zoom pill
is cleared: at the end of the scroll the bottom of the page stops above it. The pill of the
tool is not: at the top of the scroll the page starts at 74 px and the pill ends at 102 px
(138 px for « Cocher » at 1024 px, on two rows), so the first 28 px of the page (64 px for
Cocher at 1024 px) lie under the pill over nearly the whole width, and the viewer has nothing
left to scroll. A word there (a header at 20 pt from the top) cannot be clicked with
« Corriger le texte » at 100 % nor at 125 %: the click lands on the pill. From 150 % the word
comes out from under the pill, which is the only way round.

Expected: with the tool on and the page scrolled as far up as it goes, the word of the header
is not under the pill, and a click on it chooses it.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from bandeaux import close_banners


def _header_pdf() -> bytes:
    """One A4 page: « Entete » at 14 to 26 pt from the top, in the middle; a line of body text."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((270, 24), "Entete", fontsize=12)
    page.insert_text((72, 200), "Corps du texte de la page, une ligne au milieu.", fontsize=12)
    return doc.tobytes()


def test_a_word_at_the_top_of_the_page_is_not_under_the_pill_of_the_tool(page, ui):
    ui.open_bytes(page, "entete.pdf", _header_pdf())
    ui.wait_open(page, "entete.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.click_command(page, "Corriger le texte")
    expect(page.locator("#tool-pill")).to_be_visible()
    close_banners(page)  # « Document ouvert » lies there for five seconds (step 85)
    # as far up as the page goes
    page.locator("#viewer").hover(position={"x": 30, "y": 300})
    page.mouse.wheel(0, -3000)
    page.wait_for_timeout(200)
    box = page.locator("#page-image").bounding_box()
    scale = box["width"] / 595
    x, y = box["x"] + 288 * scale, box["y"] + 20 * scale  # the middle of « Entete »
    assert 0 < y < page.viewport_size["height"], "the header is not in the window"  # the decor

    covered = page.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('#tool-pill')", [x, y])
    scroll_top = page.evaluate("document.getElementById('viewer').scrollTop")
    assert not covered, (
        "the word « Entete », 20 pt from the top of the page, lies under the pill of the tool "
        f"(point {x:.0f}, {y:.0f}) and the viewer cannot scroll further up (scrollTop {scroll_top})")
    page.mouse.click(x, y)
    expect(page.locator("#panel-slot .ph .back")).to_be_visible()  # the word is chosen


def test_at_1024_px_the_page_scrolls_out_from_under_the_two_rows_of_cocher_and_does_not_jump(page, ui):
    """The pill of Cocher on two rows at 1024 px: the top of the page can still be brought below
    it, and the page does not move on the screen when the pill shows or goes."""
    page.set_viewport_size({"width": 1024, "height": 720})
    ui.open_bytes(page, "entete.pdf", _header_pdf())
    ui.wait_open(page, "entete.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    image = page.locator("#page-image")
    before = image.bounding_box()["y"]

    ui.click_command(page, "Cocher")
    pill = page.locator("#tool-pill")
    expect(pill).to_be_visible()
    page.wait_for_timeout(200)
    assert abs(image.bounding_box()["y"] - before) < 1, "the page jumped when the pill showed"
    page.locator("#viewer").hover(position={"x": 30, "y": 300})
    page.mouse.wheel(0, -3000)
    page.wait_for_timeout(200)
    top, bottom = image.bounding_box()["y"], pill.bounding_box()
    assert top >= bottom["y"] + bottom["height"], (
        f"the top of the page ({top:.0f}) stays under the pill of Cocher (bottom "
        f"{bottom['y'] + bottom['height']:.0f}) at the top of the scroll")

    shown = image.bounding_box()["y"]
    page.keyboard.press("Escape")
    expect(pill).to_be_hidden()
    page.wait_for_timeout(200)
    after = image.bounding_box()["y"]
    assert abs(after - shown) < 1 or abs(after - before) < 1, "the page jumped when the pill went"
