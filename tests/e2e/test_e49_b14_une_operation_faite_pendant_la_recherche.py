"""Step 49, a search made again after an operation (round 4, B12) makes the page of the occurrence current and selected.

Defect: since round 4, an operation that changes the document (here « Tourner à droite » of the
panel « Pages ») makes the search again and calls reveal(true); when the current occurrence is in
the view but under the bar, reveal scrolls by Editor.showAt, which makes the page of the
occurrence current and, with one page selected, the selected page (core.js makeCurrent). The
page the user chose (page 2, selected by the scroll, its thumbnail marked) is silently replaced
by page 1: the next « Tourner à droite » turns page 1, a page the user never chose.

How a user gets there: 1280 x 800, a document of 3 pages whose page 1 carries the word at its
foot on the right, Ctrl+F, the word typed, the wheel turned until page 2 fills the view (page 2
current and selected, the occurrence at the top of the view, under the bar), then two clicks on
« Tourner à droite ».

Expected (recipe point 6 and point 9, and the comment of reveal: « the page shown stays
current »): the search placed again may move the bar or the view, but the page chosen for the
operations stays page 2; the two rotations turn page 2, never page 1.
"""

from __future__ import annotations

import re

import pymupdf
from playwright.sync_api import expect


def _doc() -> bytes:
    doc = pymupdf.open()
    for n in range(3):
        p = doc.new_page(width=595, height=842)
        for i in range(24):
            p.insert_text((60, 90 + 28 * i), f"Ligne {i} du texte ordinaire pour remplir la page.", fontsize=13)
        if n == 0:
            p.insert_text((420, 828), "Bas de page : cible", fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


GEOM = """() => {
  const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const meets = (a, b) => !(a[3] <= b[1] || a[1] >= b[3] || a[2] <= b[0] || a[0] >= b[2]);
  const bar = box(document.getElementById('find-bar'));
  const hit = box(document.querySelector('.find-hit.find-cur'));
  const v = document.getElementById('viewer');
  return {bar, hit, under: meets(hit, bar), scroll: v.scrollTop, viewTop: v.getBoundingClientRect().top,
          page: Editor.state.page, selection: Editor.state.selection.slice(),
          low: document.getElementById('find-bar').classList.contains('find-low')};
}"""

ROTATIONS = "() => Editor.state.doc.pages.map((p) => p.rotation)"


def test_a_search_made_again_keeps_the_page_chosen_for_the_operations(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    ui.open_bytes(page, "pied.pdf", _doc())
    ui.wait_open(page, "pied.pdf", 3)

    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("cible")
    expect(page.locator("#find-count")).to_have_text("1 sur 1")
    page.wait_for_timeout(400)

    # the wheel brings page 2 into the view, the occurrence of page 1 left at the top, under the bar
    g = page.evaluate(GEOM)
    delta = g["hit"][1] - (g["bar"][1] + 4)
    page.mouse.move(640, 500)
    page.mouse.wheel(0, delta)
    page.wait_for_timeout(800)   # the scroll settles, the most visible page becomes current
    before = page.evaluate(GEOM)
    print("before", before, "rotations", page.evaluate(ROTATIONS))
    # preconditions, read apart: page 2 current and selected, its thumbnail marked, the occurrence
    # in the view
    assert before["page"] == 1 and before["selection"] == [1], before
    expect(page.locator('.thumb[data-page="1"]')).to_have_class(re.compile(r"\bis-sel\b"))
    assert before["hit"][3] > before["viewTop"], before

    turn = page.get_by_role("button", name="Tourner à droite").first
    turn.click()
    expect(page.locator("#btn-undo")).to_be_enabled()
    expect(page.locator("#find-count")).to_have_text("1 sur 1")
    page.wait_for_timeout(600)
    after = page.evaluate(GEOM)
    first = page.evaluate(ROTATIONS)
    # precondition, read apart: the first click turned page 2, the page chosen
    assert first == [0, 90, 0], first

    turn.click()
    expect(page.locator("#find-count")).to_have_text("1 sur 1")
    page.wait_for_function("() => Editor.state.doc.pages.map((p) => p.rotation).join() !== '0,90,0'")
    rot = page.evaluate(ROTATIONS)
    assert rot == [0, 180, 0], (
        f"the second « Tourner à droite » did not turn page 2, the page chosen: rotations {rot}; "
        f"page and selection before the first click {before['page']} {before['selection']}, "
        f"after the search made again {after['page']} {after['selection']}")
