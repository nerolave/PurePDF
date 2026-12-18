"""Step 53, defect of the ergonomics pass: in a window of 1280 x 800 (the window of the application
opens at 1280 x 860, app/window.py), the window « Numéros et tampons » is taller than the screen
and cannot be scrolled (``dialog { overflow: hidden }`` of app.css): the bottom of the preview,
where the stamp goes by default (« En bas au centre »), and the buttons « Valider » and « Fermer »
lie under the bottom edge, out of reach of the mouse and of the eye.

Expected (recipe, point 6): the preview shows the current page with its stamp before « Valider »,
and « Valider » can be reached; any fix serves (a shorter window, a preview that fits, a window
that scrolls). The check reads the boxes as laid out, without the programmatic scroll a click of
Playwright does on its own.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g

REACH = """(sel) => {
  const el = document.querySelector(sel);
  const r = el.getBoundingClientRect();
  if (r.top >= 0 && r.bottom <= innerHeight) return true;
  // otherwise a box of the window must let the human scroll to it
  for (let n = el.parentElement; n; n = n.parentElement) {
    const s = getComputedStyle(n);
    if (/(auto|scroll)/.test(s.overflowY) && n.scrollHeight > n.clientHeight) return true;
    if (n.tagName === 'DIALOG') break;
  }
  return false;
}"""


def test_valider_and_the_stamp_of_the_preview_are_within_reach_at_1280_by_800(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    page.wait_for_function("""() => { const i = document.getElementById('tampons-preview');
      return i.src.startsWith('data:image/png') && i.complete && i.naturalWidth > 0; }""")
    # precondition: the place of the stamp is the bottom of the page, as the window opens
    expect(dialog.get_by_label("Place")).to_have_value("bottom-center")
    assert page.evaluate("innerHeight") == 800
    unreachable = [sel for sel in ('#tampons-dialog button[value="ok"]', '#tampons-dialog button[value="cancel"]',
                                   "#tampons-preview")
                   if not page.evaluate(REACH, sel)]
    assert unreachable == [], (unreachable, page.evaluate(
        "() => { const d = document.getElementById('tampons-dialog'); return [d.scrollHeight, d.clientHeight,"
        " getComputedStyle(d).overflowY, document.querySelector('#tampons-dialog button[value=ok]').getBoundingClientRect().top]; }"))
