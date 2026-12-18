"""Step 67, point 4: the tool « Main » scrolls the document by a press then a drag.

Recipe: .claude/conv/editeur-pdf/recettes/67.md. The drag is a real one, by the mouse of
Playwright; what the tool must not do (select, lay, change) is read on the page and the engine.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs


def _open_zoomed(page, ui):
    ui.open_bytes(page, "doc.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "doc.pdf", 3)
    # zoomed in, so that the page is wider than the area: the hand scrolls both ways
    for _ in range(4):
        page.locator("#btn-zoom-in").click()
    page.wait_for_function("(() => { const v = document.getElementById('viewer');"
                           " return v.scrollWidth > v.clientWidth + 100 && v.scrollHeight > v.clientHeight + 300; })()")


def _scroll(page):
    return page.evaluate("(() => { const v = document.getElementById('viewer'); return [v.scrollLeft, v.scrollTop]; })()")


def _drag(page, dx, dy):
    v = page.locator("#viewer").bounding_box()
    x, y = v["x"] + v["width"] / 2, v["y"] + v["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=4)
    cursor = page.evaluate("getComputedStyle(document.elementFromPoint(%f, %f)).cursor" % (x + dx / 2, y + dy / 2))
    page.mouse.move(x + dx, y + dy, steps=4)
    page.mouse.up()
    return cursor


def test_the_hand_is_in_the_bar_after_select(page, ui):
    expect(page.locator("#btn-main")).to_be_hidden()  # no document
    ui.open_bytes(page, "doc.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "doc.pdf", 1)
    button = page.locator("#toolbar").get_by_role("button", name="Main", exact=True)
    expect(button).to_be_visible()
    assert page.evaluate("document.getElementById('btn-select').nextElementSibling.id") == "btn-main"
    assert button.locator("use").get_attribute("href") == "#i-hand"
    expect(button).to_have_attribute("aria-pressed", "false")


def test_a_drag_scrolls_both_ways_and_changes_nothing(page, ui):
    _open_zoomed(page, ui)
    page.evaluate("(() => { const v = document.getElementById('viewer'); v.scrollLeft = 100; v.scrollTop = 200; })()")
    revision = page.evaluate("Editor.state.doc.revision")
    page.locator("#btn-main").click()
    expect(page.locator("#btn-main")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#tool-pill")).to_contain_text("Main")
    v = page.locator("#viewer").bounding_box()
    assert page.evaluate("getComputedStyle(document.elementFromPoint(%f, %f)).cursor"
                         % (v["x"] + v["width"] / 2, v["y"] + v["height"] / 2)) == "grab"
    left, top = _scroll(page)
    during = _drag(page, -80, -150)  # the hand pushes the sheet up and left: the view goes down and right
    assert during == "grabbing"
    after = _scroll(page)
    assert abs(after[0] - (left + 80)) <= 3 and abs(after[1] - (top + 150)) <= 3, (left, top, after)
    _drag(page, 60, 100)
    back = _scroll(page)
    assert abs(back[0] - (after[0] - 60)) <= 3 and abs(back[1] - (after[1] - 100)) <= 3, (after, back)
    # nothing selected, nothing laid, nothing changed
    assert page.evaluate("String(window.getSelection())") == ""
    assert page.evaluate("Editor.state.doc.revision") == revision
    expect(page.locator("#doc-modified")).to_be_hidden()
    # a plain click on the page does nothing either
    page.mouse.click(v["x"] + v["width"] / 2, v["y"] + v["height"] / 2)
    assert page.evaluate("Editor.state.doc.revision") == revision
    expect(page.locator("#btn-main")).to_have_attribute("aria-pressed", "true")


def test_escape_or_another_tool_leaves_the_hand(page, ui):
    _open_zoomed(page, ui)
    page.locator("#btn-main").click()
    expect(page.locator("#viewer")).to_have_class(__import__("re").compile(r"\bmain-on\b"))
    page.keyboard.press("Escape")
    expect(page.locator("#btn-main")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#tool-pill")).to_be_hidden()
    assert "main-on" not in (page.locator("#viewer").get_attribute("class") or "")
    # back with the tool « Sélectionner »: a drag selects words again, it does not scroll
    page.locator("#btn-main").click()
    page.locator("#btn-select").click()
    expect(page.locator("#btn-main")).to_have_attribute("aria-pressed", "false")
    before = _scroll(page)
    _drag(page, -80, 0)
    assert _scroll(page)[0] == before[0]
    # another tool takes the place of the hand
    page.locator("#btn-main").click()
    page.get_by_role("button", name="Corriger", exact=True).first.click()
    expect(page.locator("#btn-main")).to_have_attribute("aria-pressed", "false")
