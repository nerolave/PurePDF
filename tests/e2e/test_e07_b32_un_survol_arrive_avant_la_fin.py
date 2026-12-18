"""B32, recipe point 7: a hover that comes before the end of the analysis leaves the frame hidden.

Defect: with « Modifier le paragraphe » on, a mouse already over a block when the answer
of /api/richtext/analyze was still on its way framed nothing: the hover was only drawn on
the next mouse move, and a test that hovers at once failed under load.

Expected: every state of the page that depends on the analysis is computed again when the
analysis arrives, without a new mouse move: the block under a pointer that came before
the answer is framed with its kind, also when the tool was turned on with the pointer
already on the page, in the mode chosen last; a click made before the answer opens the
zone of its block. The race is made certain by holding the answer (``page.route``).
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e07_parcours import analysis, at, open_case, zone


def _hold(page) -> list:
    held: list = []
    page.route("**/api/richtext/analyze", lambda route: held.append(route))
    return held


def _release(page, held: list) -> None:
    page.wait_for_function("1")  # let the requests reach the route
    if not held:
        raise RuntimeError("precondition: no analysis was asked while the answer was held")
    for route in held:
        route.continue_()
    page.unroute("**/api/richtext/analyze")


def _press(page, name):
    """Turn a tool on from the page script, without moving the mouse (its task, Corriger, is
    opened by the test before the pointer goes on the page)."""
    page.get_by_role("button", name=name, exact=True).evaluate("b => b.click()")


def test_a_hover_before_the_analysis_is_framed_when_it_arrives(page, ui):
    open_case(page, ui, "rapport")
    ui.open_task(page, "Corriger")
    a = analysis(page)
    held = _hold(page)
    _press(page, "Modifier le paragraphe")
    page.locator("#page-image").hover(position=at(page, a["blocks"][0]["display_rect"]))
    frame = page.locator(".e07-frame")
    page.wait_for_timeout(200)
    expect(frame).to_be_hidden()
    _release(page, held)
    expect(frame).to_be_visible()
    expect(frame).to_have_attribute("data-kind", "Titre 1")


def test_a_tool_turned_on_with_the_pointer_on_the_page_frames_when_the_analysis_arrives(page, ui):
    open_case(page, ui, "rapport")
    ui.open_task(page, "Corriger")
    a = analysis(page)
    page.locator("#page-image").hover(position=at(page, a["blocks"][2]["lines"][1]["display_rect"]))
    held = _hold(page)
    _press(page, "Modifier le paragraphe")
    _press(page, "Modifier la ligne")  # the mode chosen last, before the answer
    frame = page.locator(".e07-frame")
    page.wait_for_timeout(200)
    expect(frame).to_be_hidden()
    _release(page, held)
    expect(frame).to_be_visible()
    expect(frame).to_have_attribute("data-kind", "Ligne")


def test_a_click_before_the_analysis_opens_its_block_when_it_arrives(page, ui):
    open_case(page, ui, "rapport")
    ui.open_task(page, "Corriger")
    a = analysis(page)
    mixed = a["blocks"][3]
    held = _hold(page)
    _press(page, "Modifier le paragraphe")
    page.locator("#page-image").click(position=at(page, mixed["display_rect"]))
    page.wait_for_timeout(200)
    expect(zone(page)).to_have_count(0)
    _release(page, held)
    expect(zone(page)).to_be_visible()
    assert " ".join(zone(page).inner_text().split()) == mixed["text"]
