"""Step 51, points 1 and 2: a mark posed by the mouse is moved, resized and deleted, each
gesture undone by Ctrl+Z; the mark follows the zoom and two pages side by side, and it is
posed on a scan as on a page of text."""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e51_pdfs
from test_e51_zone_a_masquer import (draw_over, drag, open_doc, redacts, screen_point, start_tool,
                                     wait_marks, word_rect)


def near(a, b, tol: float = 1.5) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def undo(page) -> None:
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press("Control+z")


def labelled(page, label: str) -> None:
    """The last step of the history is ``label`` and the marks of that revision are drawn."""
    page.wait_for_function("(l) => Editor.state.doc.undo_label === l", arg=label)
    wait_marks(page, 1)


def posed(page, ui, data=None, name="texte.pdf"):
    open_doc(page, ui, name, data or e51_pdfs.text_page())
    start_tool(page)
    target = word_rect(0, e51_pdfs.SECRET)
    draw_over(page, 0, target)
    wait_marks(page, 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    return redacts()[0][0]


def test_move_resize_delete_and_undo_each(page, ui):
    first = posed(page, ui)
    mark = page.locator(".cav-mark")
    box = mark.bounding_box()
    # moved: dragged by its middle, 30 points of the page down
    centre = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    down = screen_point(page, 0, 0, 30)[1] - screen_point(page, 0, 0, 0)[1]
    drag(page, centre, (centre[0], centre[1] + down))
    labelled(page, "Déplacement d'une zone à masquer")
    moved = redacts()[0][0]
    assert near(moved, first + (0, 30, 0, 30)), (moved, first)
    # resized: its lower right handle, 20 points right
    mark.click()
    handle = page.locator(".cav-mark .cav-handle[data-h='se']")
    expect(handle).to_be_visible()
    hb = handle.bounding_box()
    at = (hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2)
    right = screen_point(page, 0, 20, 0)[0] - screen_point(page, 0, 0, 0)[0]
    drag(page, at, (at[0] + right, at[1]))
    labelled(page, "Redimensionnement d'une zone à masquer")
    resized = redacts()[0][0]
    assert near(resized, moved + (0, 0, 20, 0)), (resized, moved)
    # deleted by Suppr, the mark chosen
    page.locator(".cav-mark").focus()
    page.keyboard.press("Delete")
    wait_marks(page, 0)
    assert redacts() == [[]]
    # each gesture undone by Ctrl+Z, in turn
    undo(page)
    wait_marks(page, 1)
    assert near(redacts()[0][0], resized)
    undo(page)
    labelled(page, "Déplacement d'une zone à masquer")
    assert near(redacts()[0][0], moved)
    undo(page)
    labelled(page, "Pose d'une zone à masquer")
    assert near(redacts()[0][0], first)
    undo(page)
    wait_marks(page, 0)
    assert redacts() == [[]]


def test_the_button_deletes_the_mark_chosen(page, ui):
    posed(page, ui)
    page.locator(".cav-mark").click()
    page.get_by_role("button", name="Supprimer la zone").click()
    wait_marks(page, 0)
    assert redacts() == [[]]
    # the content of the page stays
    from app.engine import document
    with document.locked() as doc:
        assert e51_pdfs.SECRET in doc[0].get_text()


def mark_covers_word(page, n: int, word: str) -> None:
    target = word_rect(n, word)
    box = page.locator(f".cav-mark[data-page='{n}']").bounding_box()
    for x, y in (screen_point(page, n, target.x0, target.y0), screen_point(page, n, target.x1, target.y1)):
        assert box["x"] - 2 <= x <= box["x"] + box["width"] + 2, (x, box)
        assert box["y"] - 2 <= y <= box["y"] + box["height"] + 2, (y, box)


def test_the_mark_follows_the_zoom_and_two_pages(page, ui):
    posed(page, ui, e51_pdfs.turned_cropped(), "tournee.pdf")
    mark_covers_word(page, 0, e51_pdfs.SECRET)
    before = page.locator(".cav-mark").bounding_box()
    page.evaluate("Editor.setZoom(Editor.state.zoom * 2)")
    expect(page.locator(".cav-mark")).not_to_have_attribute("style", "")
    page.wait_for_function("(w) => document.querySelector('.cav-mark').getBoundingClientRect().width > w * 1.5",
                           arg=before["width"])
    mark_covers_word(page, 0, e51_pdfs.SECRET)
    page.locator("#btn-two-pages").click()
    page.wait_for_function("() => { const s = [...document.querySelectorAll('.page-slot')];"
                           " return s.length === 2 && s[0].offsetTop === s[1].offsetTop; }")
    page.wait_for_timeout(200)
    mark_covers_word(page, 0, e51_pdfs.SECRET)


def test_a_mark_on_a_scan(page, ui):
    open_doc(page, ui, "scan.pdf", e51_pdfs.scan_without_text())
    start_tool(page)
    zone = pymupdf.Rect(60, 220, 300, 260)
    drag(page, screen_point(page, 0, zone.x0, zone.y0), screen_point(page, 0, zone.x1, zone.y1))
    wait_marks(page, 1)
    assert near(redacts()[0][0], zone)
