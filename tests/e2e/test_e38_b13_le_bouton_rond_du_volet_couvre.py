"""Step 38, B13: the round button of the navigation pane covered the top left corner of the page area.

The button « Masquer le volet de navigation » sat in #stage at left:10px top:10px, 32 px wide, over
#viewer: a click at (20, 20) of the page area, the one steps 22 and 37 use to give it the focus, went
to the button and hid the pane. Four tests of other steps fell on it in clore 38 of 2026-11-27.
Expected: the corner of the page area stays the page's; the button still hides and shows the pane.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e38_pdfs

AT_CORNER = """() => {
  const v = document.getElementById('viewer').getBoundingClientRect();
  const out = [];
  for (const [x, y] of [[5, 5], [20, 20], [40, 40]]) {
    const el = document.elementFromPoint(v.left + x, v.top + y);
    out.push(el ? (el.closest('#viewer') ? 'viewer' : (el.closest('button') || el).id || el.tagName) : null);
  }
  return out;
}"""


def _open(page, ui, tmp_path):
    path = e38_pdfs.liens_pdf(tmp_path)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)


def test_the_top_left_corner_of_the_page_area_takes_the_click(page, ui, tmp_path):
    _open(page, ui, tmp_path)
    toggle = page.get_by_role("button", name="Masquer le volet de navigation")
    expect(toggle).to_be_visible()  # precondition: the pane is shown, its button with it
    assert page.evaluate(AT_CORNER) == ["viewer", "viewer", "viewer"]
    page.locator("#viewer").click(position={"x": 20, "y": 20}, timeout=3000)
    # the click left the pane shown
    expect(toggle).to_have_attribute("aria-expanded", "true")


def test_the_button_of_the_pane_still_hides_and_shows_it(page, ui, tmp_path):
    """The other side: moved off the page area, the button still works both ways."""
    _open(page, ui, tmp_path)
    page.get_by_role("button", name="Masquer le volet de navigation").click()
    shown = page.get_by_role("button", name="Afficher le volet de navigation")
    expect(shown).to_be_visible()
    expect(shown).to_have_attribute("aria-expanded", "false")
    shown.click()
    expect(page.get_by_role("button", name="Masquer le volet de navigation")).to_have_attribute("aria-expanded", "true")
