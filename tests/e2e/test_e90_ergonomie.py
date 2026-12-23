"""Step 90, ergonomics of the pane « Fiche »: the focus, the card moved kept in sight, long lists,
the hyphens of real files, a change of the document during a drag."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e90_pdfs
from test_e71_glisser_au_doigt import centre
from test_e88_annoter import pick
from test_e90_fiche import FIRST, LAST, SECOND, THIRD, button, card, expect_texts, fiche, grip, open_fiche

ARIAL = "C:/Windows/Fonts/arial.ttf"
# the focused button and the foot of the header, which stays at the top of the pane
PLACES = """() => { const a = document.activeElement.getBoundingClientRect();
    return {top: a.top, bottom: a.bottom, head: document.querySelector('#panel-fiche .ph').getBoundingClientRect().bottom}; }"""


def pdf(*pages, font: str | None = None) -> bytes:
    """One page per list of (y, text, highlighted)."""
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page(width=600, height=800)
        if font:
            page.insert_font(fontname="F0", fontfile=font)
        for y, text, _marked in lines:
            page.insert_text((60, y), text, fontsize=11, fontname="F0" if font else "helv")
        for y, _text, marked in lines:
            if marked:
                annot = page.add_highlight_annot(pymupdf.Rect(58, y - 11, 400, y + 3))
                annot.set_colors(stroke=e90_pdfs.YELLOW)
                annot.update()
    data = doc.tobytes()
    doc.close()
    return data


def numbered(pages: int) -> bytes:
    """45 passages a page, each a sentence."""
    return pdf(*[[(60 + 15 * i, f"Passage {45 * n + i + 1} du cours.", True) for i in range(45)] for n in range(pages)])


def open_long(page, server, ui, pages):
    open_fiche(page, server, ui, numbered(pages), pages, "long.pdf")
    expect(fiche(page).locator(".fiche-card")).to_have_count(200, timeout=20_000)


# ---- the text ---------------------------------------------------------------------------------

def test_the_hyphens_written_in_arial_stay(page, server, ui):
    """MuPDF reads the hyphen of Arial and of Times as U+00AD (app/engine/fonts.py)."""
    data = pdf([(100, "Peut-être 10-20 grammes aux États-Unis", True)], font=ARIAL)
    open_fiche(page, server, ui, data, 1)
    expect_texts(page, ["Peut-être 10-20 grammes aux États-Unis"])


def test_a_range_of_numbers_cut_at_the_end_of_a_line(page, server, ui):
    doc = pymupdf.open("pdf", pdf([(100, "une dose de 10-", False), (116, "20 grammes par jour", False)]))
    one = doc[0]
    e90_pdfs.mark(one, "une dose de 10-", "20 grammes par jour")
    open_fiche(page, server, ui, doc.tobytes(), 1)
    expect_texts(page, ["Une dose de 10-20 grammes par jour"])


def test_two_items_of_a_list_over_two_pages_are_two_passages(page, server, ui):
    data = pdf([(100, "Une phrase ordinaire du cours.", False), (130, "- Le premier point de la liste", True)],
               [(60, "- Le second point de la liste", True), (90, "Une autre phrase du cours.", False)])
    open_fiche(page, server, ui, data, 2)
    expect_texts(page, ["Le premier point de la liste", "Le second point de la liste"])


# ---- the keyboard -------------------------------------------------------------------------------

def test_a_card_moved_up_stays_in_sight(page, server, ui):
    open_long(page, server, ui, 6)
    grip(page, "Passage 40 du").focus()
    for turn in range(14):
        page.keyboard.press("ArrowUp")
        expect(page.locator("#fiche-live")).to_have_text(f"Passage déplacé\u00a0: {39 - turn} sur 45.")
        at = page.evaluate(PLACES)
        assert at["top"] >= at["head"] - 1, (turn, at)


def test_shift_tab_never_goes_under_the_header(page, server, ui):
    open_long(page, server, ui, 6)
    fiche(page).locator(".fiche-go").nth(60).focus()
    for turn in range(40):
        page.keyboard.press("Shift+Tab")
        at = page.evaluate(PLACES)
        assert at["bottom"] > at["head"] + 1, (turn, at)   # not wholly hidden


def test_the_end_of_a_group_of_more_than_400(page, server, ui):
    open_long(page, server, ui, 11)
    button(page, "Par couleur").click()
    grip(page, "Passage 2 du").focus()
    page.keyboard.press("End")
    expect(page.locator("#fiche-live")).to_have_text("Passage déplacé\u00a0: 495 sur 495.")
    expect(grip(page, "Passage 2 du")).to_be_focused()


@pytest.mark.parametrize("name", ["Copier la fiche", "Exporter", "Par titre"])
def test_the_focus_stays_in_the_pane_that_an_undo_empties(page, server, ui, name):
    open_fiche(page, server, ui, e90_pdfs.lesson(marked=False))
    button(page, "Surligner un passage").click()
    pick(page, "ventricule", "gauche")
    expect_texts(page, ["Ventricule gauche"])
    page.keyboard.press("Escape")
    button(page, name).focus()
    page.keyboard.press("Control+z")
    expect(button(page, "Surligner un passage")).to_be_visible()
    page.wait_for_timeout(200)   # the browser drops the focus of a hidden button at its next frame
    assert page.evaluate("document.querySelector('#panel-fiche').contains(document.activeElement)")


# ---- the document changes under the hand --------------------------------------------------------

def test_a_passage_removed_during_a_drag(page, server, ui):
    open_fiche(page, server, ui)
    x, y = centre(grip(page, FIRST).bounding_box())
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y + 60, steps=4)
    expect(card(page, FIRST)).to_have_class("fiche-card is-moving")
    page.evaluate("""async () => { const it = Editor.annoter.items().find((i) => i.tone === 'green');
        await Editor.api('/api/annoter/remove', {json: {ids: [it.id], revision: Editor.state.doc.revision}}); await Editor.refresh(); }""")
    expect_texts(page, [FIRST, THIRD, LAST])
    page.mouse.up()
    expect_texts(page, [FIRST, THIRD, LAST])
    assert fiche(page).locator(".is-moving, .fiche-before, .fiche-after").count() == 0
    assert SECOND not in fiche(page).inner_text()
