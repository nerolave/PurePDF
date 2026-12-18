"""The page jumps when the pill of the tool goes, or is put again, while the viewer is at an end of its scroll.

Recette 09, point 8 (the pill of the tool at the top of the page) and the correction of B37:
while the pill shows, the top padding of the viewer grows by the height the pill takes (40 px,
76 px for « Cocher » on two rows at 1024 px) and the scroll moves by the same amount, « so the
page does not jump when the pill shows or goes » (core.js, clearToolPill). The scroll is moved
by ``viewer.scrollTop += moved`` without a look at its ends, where the browser clamps it:

* at the bottom of the scroll (a box ticked at the foot of the page, the last paragraph
  corrected), quitting the tool takes the padding away, the browser brings the scroll back to
  its new maximum, and the 40 px are then taken a second time: the page goes down by 40 px
  (76 px for Cocher at 1024 px) and its foot leaves the window, back under the zoom pill;
* at the top of the scroll, where B37 lets the top of the page out from under the pill, a
  pill hidden then shown again in the same gesture (« Modifier le paragraphe » to « Modifier la
  ligne » and back, « Modifier la ligne » to « Corriger le texte », « Quitter » refused on a
  modified text) loses the 40 px on the way down (the scroll is already 0) and adds them on
  the way up: the page goes up by 40 px, its top is back under the pill, and the zone being
  typed moves with it under the pointer.

Expected: the page keeps its place on the screen in each of these gestures (1 px), as it does
in the middle of the scroll.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e09_captures_aide as aide

VIEWER = """() => { const v = document.getElementById('viewer');
  return {top: v.scrollTop, max: v.scrollHeight - v.clientHeight}; }"""


def _open(page, ui, width, height):
    page.set_viewport_size({"width": width, "height": height})
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")


def _wheel(page, dy):
    page.locator("#viewer").hover(position={"x": 30, "y": 300})
    page.mouse.wheel(0, dy)
    page.wait_for_timeout(250)


@pytest.mark.parametrize("width, height, tool", [(1440, 900, "Cocher"), (1024, 720, "Cocher"),
                                                 (1440, 900, "Modifier le paragraphe")])
def test_quitting_a_tool_at_the_bottom_of_the_scroll_does_not_move_the_page(page, ui, width, height, tool):
    _open(page, ui, width, height)
    ui.click_command(page, tool)
    pill = page.locator("#tool-pill")
    expect(pill).to_be_visible()
    _wheel(page, 5000)
    image = page.locator("#page-image")
    scroll = page.evaluate(VIEWER)
    assert scroll["max"] > 0 and abs(scroll["top"] - scroll["max"]) < 1, scroll  # the decor: the end of the scroll
    shown = image.bounding_box()
    zoom_top = page.locator("#zoom-pill").bounding_box()["y"]
    assert shown["y"] + shown["height"] <= zoom_top, "the decor: the foot of the page is above the zoom pill"

    pill.get_by_role("button", name="Quitter").click()
    expect(pill).to_be_hidden()
    page.wait_for_timeout(250)

    after = image.bounding_box()
    assert abs(after["y"] - shown["y"]) < 1, (
        f"the page moved by {after['y'] - shown['y']:+.0f} px when the pill of « {tool} » went, the viewer "
        f"scrolled to its end: its foot was at {shown['y'] + shown['height']:.0f} px, above the zoom pill "
        f"({zoom_top:.0f} px), it is now at {after['y'] + after['height']:.0f} px")


@pytest.mark.parametrize("first, second", [("Modifier le paragraphe", "Modifier la ligne"),
                                           ("Modifier la ligne", "Corriger le texte")])
def test_another_tool_of_corriger_at_the_top_of_the_scroll_does_not_move_the_page(page, ui, first, second):
    _open(page, ui, 1440, 900)
    ui.click_command(page, first)
    pill = page.locator("#tool-pill")
    expect(pill).to_contain_text(first)
    _wheel(page, -5000)
    image = page.locator("#page-image")
    assert page.evaluate(VIEWER)["top"] == 0  # the decor: as far up as the page goes
    shown = image.bounding_box()["y"]
    box = pill.bounding_box()
    assert shown >= box["y"] + box["height"], "the decor: the top of the page is clear of the pill (B37)"

    ui.click_command(page, second)
    expect(pill).to_contain_text(second)
    page.wait_for_timeout(250)

    after = image.bounding_box()["y"]
    box = page.locator("#tool-pill").bounding_box()
    assert abs(after - shown) < 1, (
        f"the page moved by {after - shown:+.0f} px when « {second} » took the place of « {first} », the "
        f"viewer scrolled to its top: the top of the page was at {shown:.0f} px, clear of the pill, it is "
        f"now at {after:.0f} px, under the pill again (its bottom at {box['y'] + box['height']:.0f} px)")


def test_quitter_refused_on_a_modified_text_at_the_top_of_the_scroll_leaves_the_zone_in_place(page, ui):
    questions = []

    def refuse(dialog):
        questions.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", refuse)
    _open(page, ui, 1440, 900)
    ui.click_command(page, "Modifier le paragraphe")
    pill = page.locator("#tool-pill")
    expect(pill).to_be_visible()
    _wheel(page, -5000)
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 200 / 595, box["y"] + box["height"] * 85 / 842)  # the title
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    page.keyboard.type("abc")
    _wheel(page, -5000)
    assert page.evaluate(VIEWER)["top"] == 0  # the decor
    shown = zone.bounding_box()["y"]

    pill.get_by_role("button", name="Quitter").click()
    page.wait_for_timeout(400)

    assert questions == ["Abandonner le texte en cours de modification\u00a0?"]  # the decor: asked once, refused
    expect(zone).to_be_visible()
    after = zone.bounding_box()["y"]
    assert abs(after - shown) < 1, (
        f"the zone being typed moved by {after - shown:+.0f} px when « Quitter » was refused, the viewer "
        f"scrolled to its top: it was at {shown:.0f} px, it is now at {after:.0f} px, and the top of the "
        "page is back under the pill")
