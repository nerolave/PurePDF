"""Step 08, points 1 to 4 in Chromium: thumbnails dragged with the mouse, by pointer events.

The order is read on the pages themselves (the text "Page A"... of each page, written
apart by the extract route), never on the interface. The gesture is the mouse of
Playwright (down, several moves, up); the native HTML5 drag is not used any more,
so no dragover nor drop may reach the column.
"""

from __future__ import annotations

import base64

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_pdfs as f

RECORD = """() => {
  window.e08Events = [];
  for (const type of ['pointerdown', 'pointermove', 'pointerup', 'pointercancel', 'dragover', 'drop'])
    document.getElementById('thumbnails').addEventListener(type, () => {
      if (window.e08Events[window.e08Events.length - 1] !== type) window.e08Events.push(type);
    }, true);
}"""


def _open(page, count=5):
    f2.open_doc(page, f.named_pages_pdf(count), "lettres.pdf")
    expect(page.locator(".thumb")).to_have_count(count)
    page.wait_for_function("""Array.from(document.querySelectorAll('.thumb img'))
                              .every(i => i.complete && i.naturalHeight > 0)""")


def _point(page, n: int, part: str = "img", where: float = 0.5):
    """A point of thumbnail ``n`` (1 based): of its image, its number, or its ``where`` height."""
    thumb = f2.thumb(page, n)
    thumb.scroll_into_view_if_needed()
    if part == "img":
        box = thumb.locator("img").bounding_box()
    elif part == "label":
        # since step 09 the image sits in a span "sheet" too; the number is the span "num"
        box = thumb.locator("span.num").bounding_box()
    else:
        box = thumb.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] * where


def _press(page, start):
    page.mouse.move(*start)
    page.mouse.down()


def _move(page, start, end, steps=8):
    for i in range(1, steps + 1):
        page.mouse.move(start[0] + (end[0] - start[0]) * i / steps,
                        start[1] + (end[1] - start[1]) * i / steps)


def drag(page, start, end):
    _press(page, start)
    _move(page, start, end)
    page.mouse.up()


@pytest.mark.parametrize("part", ["img", "label"])
def test_a_thumbnail_grabbed_by_its_image_or_number_moves_its_page(page, tmp_path, part):
    """Point 1 (and 4): page A dropped between C and D; page shown, selection, message."""
    _open(page)
    page.evaluate(RECORD)
    with page.expect_response("**/api/pages/move"):
        drag(page, _point(page, 1, part), _point(page, 4, "thumb", 0.1))
    f2.wait_message(page, "success", "1 page déplacée en position 3")
    events = page.evaluate("window.e08Events")
    events = events[events.index("pointerdown"):]   # the hover before the press aside
    assert "pointermove" in events and events[-1] == "pointerup", events
    assert "dragover" not in events and "drop" not in events and "pointercancel" not in events, events
    assert f.order_by_api(page, tmp_path) == ["B", "C", "A", "D", "E"]
    assert page.evaluate("[Editor.state.page, Editor.state.selection]") == [2, [2]]
    expect(page.locator("#page-image")).to_have_attribute("data-page", "2")
    expect(f2.thumb(page, 3)).to_have_attribute("aria-current", "true")
    expect(page.locator(".drop-before, .drop-after, .dragged")).to_have_count(0)


def test_pages_selected_by_ctrl_click_move_together_in_one_operation(page, tmp_path):
    """Point 2: B and D dragged after E, in their order; one Ctrl+Z undoes, Ctrl+Y redoes."""
    _open(page)
    f2.thumb(page, 2).click()
    f2.thumb(page, 4).click(modifiers=["Control"])
    assert page.evaluate("Editor.state.selection") == [1, 3]
    # the drop point first: bringing page 5 into sight scrolls the pane (since step 67 its head has the
    # arrow on a row of its own), which would move page 4 under a point read before
    end = _point(page, 5, "thumb", 0.9)
    start = _point(page, 4)
    _press(page, start)
    _move(page, start, end)
    # point 3: the place of the drop is marked while dragging, the moved pages too
    expect(f2.thumb(page, 5)).to_have_class("thumb drop-after")
    expect(page.locator(".thumb.dragged")).to_have_count(2)
    page.mouse.up()
    f2.wait_message(page, "success", "2 pages déplacées en position 4")
    assert f.order_by_api(page, tmp_path) == ["A", "C", "E", "B", "D"]
    assert page.evaluate("Editor.state.selection") == [3, 4]
    page.locator("body").press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")
    assert f.order_by_api(page, tmp_path) == ["A", "B", "C", "D", "E"]
    page.locator("body").press("Control+y")
    page.wait_for_function("Editor.state.doc.can_undo && !Editor.state.doc.can_redo")
    assert f.order_by_api(page, tmp_path) == ["A", "C", "E", "B", "D"]


def test_release_on_its_own_place_changes_nothing(page, tmp_path):
    """Point 3: released on its own place, the same revision."""
    _open(page)
    rev = f.revision(page)
    with page.expect_response("**/api/pages/move") as response:
        drag(page, _point(page, 3), _point(page, 3, "thumb", 0.2))
    assert response.value.json()["moved"] is False
    assert f.revision(page) == rev and not f2.doc_state(page)["can_undo"]
    assert f.order_by_api(page, tmp_path) == list("ABCDE")


def test_release_out_of_the_column_changes_nothing(page, tmp_path):
    """Point 3: released over the displayed page, no move, the same revision, the marks gone."""
    _open(page)
    rev = f.revision(page)
    viewer = page.locator("#viewer").bounding_box()
    start = _point(page, 2)
    _press(page, start)
    _move(page, start, _point(page, 4, "thumb", 0.2))
    expect(f2.thumb(page, 4)).to_have_class("thumb drop-before")
    _move(page, _point(page, 4, "thumb", 0.2), (viewer["x"] + viewer["width"] / 2, viewer["y"] + 200))
    expect(page.locator(".drop-before, .drop-after")).to_have_count(0)
    page.mouse.up()
    page.wait_for_timeout(300)
    assert not any("/api/pages/move" in u for u in page.requests)
    assert f.revision(page) == rev
    expect(page.locator(".dragged")).to_have_count(0)
    assert f.order_by_api(page, tmp_path) == list("ABCDE")


def test_escape_during_the_drag_cancels_it(page, tmp_path):
    """Point 3: Escape while dragging, then release over another place: nothing changes."""
    _open(page)
    f2.thumb(page, 1).click()
    rev = f.revision(page)
    start, end = _point(page, 2), _point(page, 5, "thumb", 0.9)
    _press(page, start)
    _move(page, start, end)
    expect(page.locator(".thumb.dragged")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator(".drop-before, .drop-after, .dragged")).to_have_count(0)
    page.mouse.move(end[0], end[1] - 3)
    expect(page.locator(".drop-before, .drop-after, .dragged")).to_have_count(0)
    page.mouse.up()
    page.wait_for_timeout(300)
    assert not any("/api/pages/move" in u for u in page.requests)
    assert f.revision(page) == rev
    # the click that ends the cancelled drag is not a selection of page 2
    assert page.evaluate("[Editor.state.page, Editor.state.selection]") == [0, [0]]
    assert f.order_by_api(page, tmp_path) == list("ABCDE")


def test_a_short_press_stays_a_click_and_ctrl_click_a_multiple_selection(page):
    """Point 3: a move below the threshold selects, Ctrl+click adds; no move is asked."""
    _open(page)
    x, y = _point(page, 3)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 2, y + 2)
    page.mouse.up()
    assert page.evaluate("[Editor.state.page, Editor.state.selection]") == [2, [2]]
    x, y = _point(page, 5)
    page.keyboard.down("Control")
    page.mouse.click(x, y)
    page.keyboard.up("Control")
    assert page.evaluate("Editor.state.selection") == [2, 4]
    assert not any("/api/pages/move" in u for u in page.requests)


def test_a_pdf_dropped_on_the_column_still_opens(page, ui):
    """Point 3: the drop of a PDF file (step 02) still opens it, over the thumbnails too."""
    _open(page, 3)
    page.evaluate(
        """(b64) => {
            const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
            const dt = new DataTransfer();
            dt.items.add(new File([bytes], "depose.pdf", { type: "application/pdf" }));
            const target = document.querySelector(".thumb img");
            target.dispatchEvent(new DragEvent("dragover", { dataTransfer: dt, bubbles: true, cancelable: true }));
            target.dispatchEvent(new DragEvent("drop", { dataTransfer: dt, bubbles: true, cancelable: true }));
        }""",
        base64.b64encode(f.named_pages_pdf(2)).decode(),
    )
    ui.wait_open(page, "depose.pdf", 2)
