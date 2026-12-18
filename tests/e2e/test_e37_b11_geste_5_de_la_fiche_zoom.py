"""Step 37, recipe point 7 (the test sheet), validator t2: geste 5 shows « Zoom avant » as a loupe it is not.

Defect: ``docs/essai_mac.md`` (« Fiche d'essai.txt » of the Mac kit), geste 5, written with the fix of
B02: « Cliquez deux fois sur « Zoom avant » (la loupe avec un plus), puis appuyez sur Cmd+0 ». In the
zoom bar at the bottom of the page, « Zoom avant » is a plain plus sign (icon ``i-plus``, a cross of
two strokes). The only loupe of that bar is « Réinitialiser le zoom (100 %) » (icon ``i-zoom100``, a
circle and a handle), disabled at 100 %. The friend, who looks for a loupe, finds that one: two clicks
do nothing, and he ticks geste 5 as failed while the editor zooms.

The test opens a PDF on a Mac page and reads the icon each button of the zoom bar shows (the symbol
its <use> names). Expected: the words of geste 5 point at the « Zoom avant » button: when they call it
a loupe, its icon is a loupe (a circle in its symbol). Any fix that makes the sheet and the bar agree
passes.
"""

from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_pdfs as f8

SHEET = Path(__file__).resolve().parents[2] / "docs" / "essai_mac.md"
MAC = "Object.defineProperty(Navigator.prototype, 'platform', { get: () => 'MacIntel' });"
ICONS = """() => [...document.querySelectorAll('#zoom-pill button')].map((b) => {
    const use = b.querySelector('use');
    const id = use ? (use.getAttribute('href') || '').replace('#', '') : '';
    const symbol = id ? document.getElementById(id) : null;
    return { name: b.getAttribute('aria-label') || b.textContent.trim(), icon: id,
             loupe: !!(symbol && symbol.querySelector('circle')) };
})"""


def _geste_5() -> str:
    text = SHEET.read_text(encoding="utf-8")
    found = re.search(r"\[ \] 5\.(.*?)(?=\n\[ \] 6\.)", text, re.S)
    assert found, "geste 5 not found in the sheet"
    return " ".join(found.group(1).split())


def test_geste_5_names_the_zoom_in_button_as_it_looks(browser, server):
    geste = _geste_5()
    assert "Zoom avant" in geste
    context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    try:
        context.add_init_script(MAC)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")
        f2.open_doc(page, f8.named_pages_pdf(2), "logiciel.pdf")
        expect(page.locator("#page-image")).to_be_visible()
        expect(page.get_by_role("button", name="Zoom avant", exact=True)).to_be_visible()
        icons = page.evaluate(ICONS)
        zoom_in = next(i for i in icons if i["name"] == "Zoom avant")
        if "loupe" in geste.lower():
            loupes = [i["name"] for i in icons if i["loupe"]]
            assert zoom_in["loupe"], (
                f"geste 5 says {geste!r}; the « Zoom avant » button shows the icon {zoom_in['icon']!r} "
                f"(loupe: {zoom_in['loupe']}), the loupes of the zoom bar are {loupes}")
    finally:
        context.close()
