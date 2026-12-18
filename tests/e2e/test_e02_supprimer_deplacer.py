"""Step 02, points 2, 3, 9 and 10 in the page: delete pages, move them by dragging thumbnails."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f


# Step 08: the thumbnails are dragged by pointer events (pywebview cancels the
# native drag of an image in the window). The gesture is still the real mouse of
# Playwright, now recorded as pointer events; no native dragover nor drop is used.
GESTURE = ["pointerdown", "pointermove", "pointerup"]


def _record_drag_events(page):
    page.evaluate("""() => {
      window.dragEvents = [];
      for (const type of ['pointerdown', 'pointermove', 'pointerup', 'dragstart', 'dragover', 'drop'])
        document.getElementById('thumbnails').addEventListener(type, (e) => {
          if (window.dragEvents[window.dragEvents.length - 1] !== type) window.dragEvents.push(type);
        }, true);
    }""")


def _drag(page, source: int, target: int, where: str):
    """Drag the thumbnail of page ``source`` onto the top or bottom part of thumbnail ``target``."""
    dst = f.thumb(page, target)
    dst.scroll_into_view_if_needed()
    # lazy thumbnails grow when their image arrives: measure once it is there
    page.wait_for_function("(el) => el.complete && el.naturalHeight > 0",
                           arg=dst.locator("img").element_handle())
    box = dst.bounding_box()
    y = 4 if where == "top" else box["height"] - 4
    f.thumb(page, source).drag_to(f.thumb(page, target), target_position={"x": box["width"] / 2, "y": y})


def _gesture(page) -> list[str]:
    """Events of the drag, the hover before the press aside."""
    events = page.evaluate("window.dragEvents")
    return events[events.index("pointerdown"):] if "pointerdown" in events else events


def test_delete_selection_then_refuse_deleting_all(page, tmp_path):
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    f.thumb(page, 4).click(modifiers=["Control"])
    page.get_by_role("button", name="Supprimer", exact=True).click()
    f.wait_message(page, "success", "2 pages supprimées")
    expect(page.locator(".thumb")).to_have_count(3)
    target = tmp_path / "deleted.pdf"
    f.save_as(page, target)
    assert f.read_back(target)[0] == ["ambre", "cuivre", "ebene"]
    for n in (1, 2, 3):
        f.thumb(page, n).click(modifiers=["Control"] if n > 1 else None)
    assert page.evaluate("Editor.state.selection") == [0, 1, 2]
    page.get_by_role("button", name="Supprimer", exact=True).click()
    f.wait_message(page, "error", "Un document garde au moins une page")
    expect(page.locator(".thumb")).to_have_count(3)
    assert f.doc_state(page)["page_count"] == 3 and not f.doc_state(page)["modified"]
    page.get_by_role("button", name="Annuler", exact=True).click()
    expect(page.locator(".thumb")).to_have_count(5)


@pytest.mark.parametrize("source, target, where, expected", [
    (5, 1, "top", ["ebene", "ambre", "bleu", "cuivre", "dune"]),      # before the first
    (1, 5, "bottom", ["bleu", "cuivre", "dune", "ebene", "ambre"]),   # after the last
    (1, 4, "top", ["bleu", "cuivre", "ambre", "dune", "ebene"]),      # between two others
])
def test_drag_a_thumbnail_moves_its_page(page, tmp_path, source, target, where, expected):
    f.open_doc(page, f.words_pdf())
    _record_drag_events(page)
    _drag(page, source, target, where)
    f.wait_message(page, "success", "déplacée")
    assert _gesture(page) == GESTURE
    out = tmp_path / "moved.pdf"
    f.save_as(page, out)
    assert f.read_back(out)[0] == expected
    page.locator("body").press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")


def test_drag_the_selection_keeps_its_order_and_shows_the_drop_place(page, tmp_path):
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 1).click()
    f.thumb(page, 3).click(modifiers=["Control"])
    src = f.thumb(page, 3).bounding_box()
    dst = f.thumb(page, 5).bounding_box()
    page.mouse.move(src["x"] + src["width"] / 2, src["y"] + src["height"] / 2)
    page.mouse.down()
    page.mouse.move(dst["x"] + dst["width"] / 2, dst["y"] + 5, steps=8)
    # the place of the drop is marked while dragging
    expect(f.thumb(page, 5)).to_have_class("thumb drop-before")
    expect(page.locator(".thumb.dragged")).to_have_count(2)
    page.mouse.up()
    f.wait_message(page, "success", "2 pages déplacées en position 3")
    expect(page.locator(".drop-before, .drop-after, .dragged")).to_have_count(0)
    assert page.evaluate("Editor.state.selection") == [2, 3]
    out = tmp_path / "sel.pdf"
    f.save_as(page, out)
    assert f.read_back(out)[0] == ["bleu", "dune", "ambre", "cuivre", "ebene"]


@pytest.mark.parametrize("target, where", [(3, "top"), (3, "bottom"), (4, "top")])
def test_drop_at_its_own_place_changes_nothing(page, target, where):
    f.open_doc(page, f.words_pdf())
    _record_drag_events(page)
    with page.expect_response("**/api/pages/move") as response:
        _drag(page, 3, target, where)
    assert response.value.json()["moved"] is False
    assert _gesture(page) == GESTURE
    state = f.doc_state(page)
    assert not state["can_undo"] and not state["modified"]
    expect(page.get_by_role("button", name="Annuler", exact=True)).to_be_disabled()
