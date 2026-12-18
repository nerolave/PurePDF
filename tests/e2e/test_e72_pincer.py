"""Step 72, the negative control: two fingers that part zoom the PDF in, that close zoom it out.

Recipe: .claude/conv/editeur-pdf/recettes/72.md, points 1, 2, 4 and 6. The fingers are Chromium's
own: a context with ``has_touch`` and the touch events of the DevTools protocol
(``Input.dispatchTouchEvent``) with two ``touchPoints``, which the browser turns into touch and
pointer events and into its own pinch zoom where ``touch-action`` lets it. Nothing is made up in
JavaScript. Before the step, a pinch left the zoom of the editor as it was.

The helpers (``pinch``, ``touches``) serve the other tests of the step.
"""

from __future__ import annotations

import math

from playwright.sync_api import expect

from test_e71_glisser_au_doigt import finger_page, open_doc  # noqa: F401


def touches(page, kind: str, points) -> None:
    """One event of the touch screen: ``points`` are the fingers still on it, [(x, y), ...]."""
    page.cdp.send("Input.dispatchTouchEvent", {
        "type": kind, "touchPoints": [{"x": x, "y": y, "id": i + 1} for i, (x, y) in enumerate(points)]})


def fingers(centre, gap: float) -> list[tuple[float, float]]:
    """Two fingers on a horizontal line, ``gap`` pixels apart, around ``centre``."""
    return [(centre[0] - gap / 2, centre[1]), (centre[0] + gap / 2, centre[1])]


def pinch(page, centre, d0: float, d1: float, steps: int = 12, end=None, lift: bool = True) -> None:
    """Two fingers put ``d0`` apart around ``centre``, brought ``d1`` apart around ``end``
    (``centre`` if not given) in ``steps`` moves, then lifted."""
    end = end or centre
    touches(page, "touchStart", fingers(centre, d0))
    for k in range(1, steps + 1):
        t = k / steps
        at = (centre[0] + (end[0] - centre[0]) * t, centre[1] + (end[1] - centre[1]) * t)
        touches(page, "touchMove", fingers(at, d0 + (d1 - d0) * t))
        page.wait_for_timeout(20)
    if lift:
        touches(page, "touchEnd", [])
        page.wait_for_timeout(150)


def zoom(page) -> float:
    return page.evaluate("Editor.state.zoom")


def viewer_centre(page) -> tuple[float, float]:
    box = page.locator("#viewer").bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def sizes(page) -> dict:
    """What a visual zoom of the window would change: its scale, and the size of the bars and panes."""
    return page.evaluate("""() => {
        const out = {scale: visualViewport.scale, width: visualViewport.width};
        for (const id of ['btn-zoom-in', 'zoom-factor', 'thumbnails', 'viewer']) {
            const r = document.getElementById(id).getBoundingClientRect();
            out[id] = [Math.round(r.width), Math.round(r.height)];
        }
        return out;
    }""")


def test_parting_two_fingers_zooms_in_and_closing_them_zooms_out_as_the_gesture_goes(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    c = viewer_centre(page)
    # parting from 100 to 200 pixels: the zoom follows while the fingers are still down
    pinch(page, c, 100, 200, lift=False)
    page.wait_for_function("Math.abs(Editor.state.zoom - 2) < 0.05")
    expect(page.locator("#zoom-factor")).to_have_text(f"{round(zoom(page) * 100)} %")
    touches(page, "touchEnd", [])
    page.wait_for_timeout(150)
    assert abs(zoom(page) - 2) < 0.05, zoom(page)
    expect(page.locator("#zoom-factor")).to_have_text("200 %")
    # closing from 300 to 100 pixels: a third of it
    pinch(page, viewer_centre(page), 300, 100)
    assert abs(zoom(page) - 2 / 3) < 0.03, zoom(page)
    expect(page.locator("#zoom-factor")).to_have_text(f"{round(zoom(page) * 100)} %")


def test_the_zoom_of_a_pinch_stays_within_10_and_800_percent(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    c = viewer_centre(page)
    pinch(page, c, 400, 20)
    pinch(page, c, 400, 20)
    assert abs(zoom(page) - 0.1) < 1e-6, zoom(page)
    expect(page.locator("#zoom-factor")).to_have_text("10 %")
    for _ in range(3):
        pinch(page, viewer_centre(page), 40, 400)
    assert abs(zoom(page) - 8) < 1e-6, zoom(page)
    expect(page.locator("#zoom-factor")).to_have_text("800 %")


def test_the_point_between_the_fingers_stays_under_them(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    slot = page.locator(".page-slot[data-page='0']")
    box = slot.bounding_box()
    # a point of the first page off its centre, then where it is after the pinch
    at = (box["x"] + box["width"] * 0.3, box["y"] + box["height"] * 0.25)
    fx = (at[0] - box["x"]) / box["width"]
    fy = (at[1] - box["y"]) / box["height"]
    end = (at[0] + 40, at[1] + 30)   # the fingers drift as they part
    pinch(page, at, 80, 200, end=end)
    assert abs(zoom(page) - 2.5) < 0.05, zoom(page)
    now = slot.bounding_box()
    point = (now["x"] + fx * now["width"], now["y"] + fy * now["height"])
    assert math.hypot(point[0] - end[0], point[1] - end[1]) < 4, (point, end)


def test_a_pinch_zooms_the_editor_only_never_the_window_itself(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    before = sizes(page)
    assert before["scale"] == 1, before
    pinch(page, viewer_centre(page), 100, 250)
    assert abs(zoom(page) - 2.5) < 0.05, zoom(page)
    assert sizes(page) == before
    # on a pane or a bar, two fingers zoom nothing at all
    thumbs = page.locator("#thumbnails").bounding_box()
    pinch(page, (thumbs["x"] + thumbs["width"] / 2, thumbs["y"] + thumbs["height"] / 2), 40, 160)
    bar = page.locator("#zoom-factor").bounding_box()
    pinch(page, (bar["x"] + bar["width"] / 2, bar["y"] + bar["height"] / 2), 30, 200)
    assert abs(zoom(page) - 2.5) < 0.05, zoom(page)
    assert sizes(page) == before
