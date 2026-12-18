"""Step 81, defect of the validator: in a document that mixes portrait and landscape pages, the mode
« Présentation » at one page across the width (the default) shows a landscape page wider than the
screen, its right part cut and out of reach (the bar of the scroll is hidden in the mode).

Expected (recette point 3, « une page en largeur », and docs/guide.md, « Le mode « Présentation » »:
« une page plus large que haute (une diapositive) tient alors entière à l'écran »): every page shown
by the arrows fits the width of the screen.
"""

from __future__ import annotations

import pymupdf

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def _pdf() -> bytes:
    doc = pymupdf.open()
    for i, (w, h) in enumerate([(595, 842), (842, 595), (595, 842)]):
        doc.new_page(width=w, height=h).insert_text((72, 120), f"Page {i + 1}", fontsize=36)
    data = doc.tobytes()
    doc.close()
    return data


def test_a_landscape_page_among_portrait_pages_fits_the_width_of_the_screen(page, ui):
    ui.open_bytes(page, "mixte.pdf", _pdf())
    ui.wait_open(page, "mixte.pdf", 3)
    page.wait_for_function("() => document.querySelectorAll('#page-column > .page-slot').length === 3")
    # precondition: page 2 of the document is wider than high, pages 1 and 3 higher than wide
    sizes = page.evaluate("() => Editor.state.doc.pages.map((p) => [p.width, p.height])")
    assert sizes[1][0] > sizes[1][1] and sizes[0][0] < sizes[0][1], sizes
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("F5")
    page.wait_for_function("() => document.documentElement.classList.contains('e81-on')")
    page.wait_for_timeout(300)
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    assert page.evaluate("Editor.state.page") == 1, "precondition: the arrow did not go to page 2"
    box = page.evaluate("""() => { const v = document.getElementById('viewer');
      const s = document.querySelectorAll('#page-column > .page-slot')[1];
      return {page: s.getBoundingClientRect().width, screen: v.clientWidth}; }""")
    page.keyboard.press("Escape")
    assert box["page"] <= box["screen"] + 1, (
        f"the landscape page is {box['page']:.0f} px wide on a screen of {box['screen']} px: its right part is cut")
