"""Step 69, recette point 7, zoom: the place of a script stays outside the screen.

Defect: at a zoom where the page is wider than the page area (200 %), a click on a script of
« Détails » whose field lies on the right of the page scrolls only vertically: the frame of the
place is drawn, the item says it is shown (aria-pressed true), but the frame is outside the
visible part of #viewer, on the right, and the user sees nothing. Expected (point 7): the click
brings the place on the screen and highlights it, so the frame lies inside the visible part of
the page area, whatever the zoom.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect


def _pdf() -> bytes:
    """One page: field « x » on the left, field « r » on the right, whose calculation reads « x »."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((50, 40), "Page 1", fontsize=14)
    xrefs = {}
    for name, rect in {"x": (20, 100, 120, 118), "r": (470, 700, 585, 718)}.items():
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(rect)
        w.field_value = ""
        doc[0].add_widget(w)
        xrefs[name] = w.xref
    doc.xref_set_key(xrefs["r"], "AA", "<</C <</S/JavaScript/JS (event.value = this.getField\\(\"x\"\\).value;)>> >>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % xrefs["r"])
    return doc.tobytes()


def test_the_place_of_a_script_on_the_right_of_a_zoomed_page_comes_on_the_screen(page, ui):
    ui.open_bytes(page, "zoom.pdf", _pdf())
    ui.wait_open(page, "zoom.pdf", 1)
    page.wait_for_function("() => window.EditorJavascript && EditorJavascript.state()"
                           " && EditorJavascript.state().open_id !== undefined")
    for _ in range(12):   # « Zoom avant » until 200 % at least
        if page.evaluate("Editor.state.zoom") >= 2:
            break
        page.locator("#btn-zoom-in").click()
        page.wait_for_timeout(150)
    assert page.evaluate("Editor.state.zoom") >= 2
    page.evaluate("() => { const v = document.getElementById('viewer'); v.scrollLeft = 0; v.scrollTop = 0; }")
    page.locator("#js-banner").get_by_role("button", name="Détails").click()
    item = page.locator("#js-details-list .js-item").filter(has_text="champ « r »")
    expect(item).to_have_count(1)
    item.click()
    mark = page.locator(".js-mark")
    expect(mark).to_have_count(1)                       # precondition: the frame is drawn
    expect(item).to_have_attribute("aria-pressed", "true")
    page.wait_for_timeout(300)
    got = page.evaluate("""() => { const v = document.getElementById('viewer');
      const r = v.getBoundingClientRect(), m = document.querySelector('.js-mark').getBoundingClientRect();
      return {left: r.left, top: r.top, right: r.left + v.clientWidth, bottom: r.top + v.clientHeight,
              mleft: m.left, mtop: m.top, mright: m.right, mbottom: m.bottom,
              scrollWidth: v.scrollWidth, clientWidth: v.clientWidth}; }""")
    assert got["scrollWidth"] > got["clientWidth"], got   # precondition: the page is wider than the area
    inside = (got["mleft"] >= got["left"] and got["mright"] <= got["right"]
              and got["mtop"] >= got["top"] and got["mbottom"] <= got["bottom"])
    assert inside, f"the frame of the place is outside the visible part of the page area: {got}"
