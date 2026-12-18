"""Step 25, B07 (01/B22): the focus ring of a thumbnail has the colour and thickness of the mark
of the selection.

Defect: the keyboard focus of a thumbnail is the ring of every control (app.css ``:focus-visible``,
outline 2 px solid in the accent colour) and the mark of a selected thumbnail is a ring of 2 px
in the same accent colour around its sheet: going through the thumbnails with Tab, the
thumbnail that has the focus looks like one more selected page.

Expected: the focus of a thumbnail is told apart from the selection, by its colour, in both
themes.
"""

from __future__ import annotations

from fixtures import e03_pdfs

_READ = """() => {
  const focused = document.querySelector('.thumb[data-page="1"]');
  const selected = document.querySelector('.thumb[data-page="0"]');
  const f = getComputedStyle(focused), s = getComputedStyle(selected.querySelector('.sheet'));
  const ring = s.boxShadow.match(/^(rgba?\\([^)]*\\)) 0px 0px 0px (\\d+)px/);
  return {focused: document.activeElement === focused, visible: focused.matches(':focus-visible'),
          selected: selected.classList.contains('is-sel'), focus_sel: focused.classList.contains('is-sel'),
          outline: [f.outlineStyle, f.outlineColor, f.outlineWidth],
          selection: ring ? [ring[1], ring[2] + 'px'] : s.boxShadow};
}"""


def test_the_focus_of_a_thumbnail_is_not_the_mark_of_the_selection(page, ui):
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    gaps = []
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
        page.locator('.thumb[data-page="0"]').click()
        # the keyboard brings the focus to the second thumbnail, not selected
        page.locator('.thumb[data-page="1"]').focus()
        page.keyboard.press("Shift")
        got = page.evaluate(_READ)
        if not (got["focused"] and got["visible"] and got["selected"]) or got["focus_sel"]:
            raise RuntimeError(f"the thumbnails are not in the state to compare: {got}")
        style, colour, width = got["outline"]
        if style == "none" or width == "0px":
            gaps.append(f"{theme}: no focus ring on the thumbnail ({got['outline']})")
        elif colour == got["selection"][0]:
            gaps.append(f"{theme}: focus ring {got['outline']} in the colour of the selection mark "
                        f"{got['selection']}")
    assert not gaps, gaps
