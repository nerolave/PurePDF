"""Step 81, recette points 1 to 6 in Chromium: the mode « Présentation ».

1. F5, or the command « Présentation » of « Pages », shows the pages alone over the window, on the
   background of the theme (black at the choice of « Options » since step 89):
   no bar, no panel, no zoom pill.
2. Read only: the keys and the clicks of the editor change nothing while the mode is on.
3. One page across the width by default; 2, 3 or 4 side by side by the keys 2 to 4.
4. Échap gives the editor back at the same page, the same zoom, the same scroll, the same task.
5. A change not saved yet is shown in the mode and still there after it.
6. The arrows go to the next and the previous page (row of pages), the wheel still scrolls.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

STATE = """() => ({
  on: document.documentElement.classList.contains('e81-on'),
  page: Editor.state.page, zoom: Editor.state.zoom,
  top: document.getElementById('viewer').scrollTop,
  count: Editor.state.doc ? Editor.state.doc.page_count : 0,
})"""

ROWS = """() => {
  const tops = [...document.querySelectorAll('#page-column > .page-slot')].map((s) => s.offsetTop);
  return tops.filter((t, i) => i === 0 || Math.abs(t - tops[i - 1]) >= 1).length;
}"""

# the page whose middle is nearest the middle of the screen
SHOWN = """() => {
  const v = document.getElementById('viewer');
  const mid = v.getBoundingClientRect().top + v.clientHeight / 2;
  const slots = [...document.querySelectorAll('#page-column > .page-slot')];
  let best = -1, gap = Infinity;
  slots.forEach((s, i) => { const r = s.getBoundingClientRect(); const d = Math.abs((r.top + r.bottom) / 2 - mid);
    if (r.bottom > v.getBoundingClientRect().top && d < gap) { gap = d; best = i; } });
  return best;
}"""


def _pdf(pages: int = 8, landscape: bool = False) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        w, h = (842, 595) if landscape else (595, 842)
        p = doc.new_page(width=w, height=h)
        p.insert_text((72, 120), f"Page numero {i + 1}", fontsize=36)
    data = doc.tobytes()
    doc.close()
    return data


def _open(page, ui, name="presentation.pdf", pages=8, landscape=False):
    ui.open_bytes(page, name, _pdf(pages, landscape))
    ui.wait_open(page, name, pages)
    page.wait_for_function("() => document.querySelectorAll('#page-column > .page-slot').length > 0")


def _enter(page):
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("F5")
    page.wait_for_function("() => document.documentElement.classList.contains('e81-on')")
    page.wait_for_timeout(150)


def _state(page):
    return page.evaluate(STATE)


def test_f5_shows_the_pages_alone_and_escape_gives_the_editor_back(page, ui):
    _open(page, ui)
    ui.open_task(page, "Pages")
    page.evaluate("() => Editor.showAt(2, document.querySelectorAll('#page-column > .page-slot')[2].offsetTop, null)")
    page.wait_for_timeout(200)
    before = _state(page)
    assert before["page"] == 2
    _enter(page)
    # 1. over the whole window, nothing of the editor in view
    box = page.locator("#viewer").bounding_box()
    size = page.viewport_size
    assert abs(box["x"]) < 1 and abs(box["y"]) < 1, box
    assert abs(box["width"] - size["width"]) < 2 and abs(box["height"] - size["height"]) < 2, (box, size)
    # step 89: the background of the theme; black is a choice of « Options » (test_e89_barre_presentation.py)
    assert page.evaluate("getComputedStyle(document.getElementById('viewer')).backgroundColor"
                         " === getComputedStyle(document.body).backgroundColor")
    for hidden in ["#toolbar", "#zoom-pill", "#side", "#rail", "nav.thumbs"]:
        loc = page.locator(hidden).first
        if loc.count():
            hit = page.evaluate("""(sel) => { const el = document.querySelector(sel); const r = el.getBoundingClientRect();
              if (!r.width || !r.height) return true;
              const x = r.left + r.width / 2, y = r.top + r.height / 2;
              const top = document.elementFromPoint(x, y); return !top || !el.contains(top); }""", hidden)
            assert hit, f"{hidden} is still in view in the mode"
    # 3. one page across the width by default
    assert page.evaluate(ROWS) == 8
    assert page.evaluate(SHOWN) == 2
    # 4. Échap: the same page, zoom and scroll, the same task open
    page.keyboard.press("Escape")
    page.wait_for_function("() => !document.documentElement.classList.contains('e81-on')")
    page.wait_for_timeout(200)
    after = _state(page)
    assert after["page"] == before["page"]
    assert abs(after["zoom"] - before["zoom"]) < 1e-6
    assert abs(after["top"] - before["top"]) < 2, (before, after)
    expect(page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Pages", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#toolbar")).to_be_visible()


def test_the_command_of_pages_enters_the_mode(page, ui):
    button = ui.command(page, "Présentation")
    expect(button).to_be_disabled()
    _open(page, ui, pages=3)
    button = ui.command(page, "Présentation")
    expect(button).to_be_enabled()
    expect(button).to_have_attribute("aria-keyshortcuts", "F5")
    button.click()
    page.wait_for_function("() => document.documentElement.classList.contains('e81-on')")
    page.keyboard.press("Escape")
    page.wait_for_function("() => !document.documentElement.classList.contains('e81-on')")


def test_the_arrows_go_page_by_page_and_the_wheel_scrolls(page, ui):
    _open(page, ui, pages=5, landscape=True)
    _enter(page)
    assert page.evaluate(SHOWN) == 0
    for expected in [1, 2, 3]:
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(120)
        assert page.evaluate(SHOWN) == expected
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(120)
    assert page.evaluate(SHOWN) == 2
    page.keyboard.press("PageDown")
    page.keyboard.press("ArrowDown")
    page.wait_for_timeout(120)
    assert page.evaluate(SHOWN) == 4
    page.keyboard.press("ArrowRight")   # the last page: nothing further
    page.wait_for_timeout(120)
    assert page.evaluate(SHOWN) == 4
    page.keyboard.press("Home")
    page.wait_for_timeout(120)
    assert page.evaluate(SHOWN) == 0
    # a landscape page fits the screen whole: its height is no more than the screen
    fits = page.evaluate("""() => { const s = document.querySelector('#page-column > .page-slot');
      return s.offsetHeight <= document.getElementById('viewer').clientHeight + 1; }""")
    assert fits
    top = _state(page)["top"]
    page.mouse.move(300, 300)
    page.mouse.wheel(0, 400)
    page.wait_for_timeout(200)
    assert _state(page)["top"] > top + 100, "the wheel no longer scrolls in the mode"


def test_two_to_four_pages_side_by_side(page, ui):
    _open(page, ui, pages=8)
    _enter(page)
    for n, rows in [(2, 4), (3, 3), (4, 2), (1, 8)]:
        page.keyboard.press(str(n))
        page.wait_for_timeout(150)
        assert page.evaluate(ROWS) == rows, f"{n} side by side gave {page.evaluate(ROWS)} rows"
    page.keyboard.press("4")
    page.wait_for_timeout(150)
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(150)
    assert page.evaluate(SHOWN) in (4, 5, 6, 7), "the arrow did not go to the second row of four"
    # the choice is kept for the next time
    page.keyboard.press("Escape")
    _enter(page)
    assert page.evaluate(ROWS) == 2
    page.keyboard.press("1")
    page.keyboard.press("Escape")


def test_nothing_changes_the_document_in_the_mode(page, ui):
    _open(page, ui, pages=3)
    ui.open_task(page, "Pages")
    expect(page.locator("#doc-modified")).to_be_hidden()
    _enter(page)
    # the keys of the editor: delete the page, undo, rotate, save, zoom
    for key in ["Delete", "Control+z", "Control+s", "Control+Shift+s", "Control+p", "Control+a", "+", "-", "Control+0", "Tab", "Control+o"]:
        page.keyboard.press(key)
    page.wait_for_timeout(150)
    # the clicks on the page and the double clicks, the right click
    page.mouse.click(400, 300)
    page.mouse.dblclick(400, 300)
    page.mouse.click(400, 300, button="right")
    page.wait_for_timeout(200)
    assert page.locator("dialog[open]").count() == 0
    s = _state(page)
    assert s["on"] and s["count"] == 3
    expect(page.locator("#doc-modified")).to_be_hidden()
    page.keyboard.press("Escape")
    page.wait_for_function("() => !document.documentElement.classList.contains('e81-on')")
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert _state(page)["count"] == 3


def test_a_change_not_saved_is_shown_and_kept(page, ui):
    _open(page, ui, pages=3)
    ui.click_command(page, "Tourner à droite")
    expect(page.locator("#doc-modified")).to_be_visible()
    page.wait_for_function("() => { const s = document.querySelector('#page-column > .page-slot'); return s.offsetWidth > s.offsetHeight; }")
    _enter(page)
    # the page turned is shown turned (wider than high) in the mode
    assert page.evaluate("() => { const s = document.querySelector('#page-column > .page-slot'); return s.offsetWidth > s.offsetHeight; }")
    page.keyboard.press("Escape")
    page.wait_for_function("() => !document.documentElement.classList.contains('e81-on')")
    expect(page.locator("#doc-modified")).to_be_visible()
    assert page.evaluate("() => Editor.state.doc.pages[0].width > Editor.state.doc.pages[0].height")
