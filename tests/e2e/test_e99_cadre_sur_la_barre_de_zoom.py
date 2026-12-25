"""Step 99-ecrans, ergonomics pass: the frames of the tables found, over the bars of the page."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from test_ia_ecrans import dialog, readers, scan, tool  # noqa: F401 (readers is a fixture)

UNDER = """(name) => { const bar = document.querySelector(name === 'Quitter' ? '#tool-pill' : '.zoom');
  const b = [...bar.querySelectorAll('button')].find((n) => (n.getAttribute('aria-label') || n.textContent).startsWith(name));
  const r = b.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2, hit = document.elementFromPoint(x, y);
  const under = document.elementsFromPoint(x, y).some((n) => n.classList.contains('ia-found'));
  return { x, y, reached: b.contains(hit), under, hit: hit.getAttribute('aria-label') || hit.className }; }"""


@pytest.mark.parametrize("name", ["Zoom avant", "Quitter"])
def test_a_frame_never_covers_the_bars(page, server, readers, name):  # noqa: F811
    """Défaut : le cadre d'un tableau trouvé passe devant la barre de zoom. Un clic sur « Zoom avant » (ou sur une
    page suivante) ouvre alors « Relire le tableau » et lance une lecture au lieu de zoomer.
    Attendu : les barres restent devant les cadres, et leurs boutons répondent."""
    readers.found = [[20.0, 5.0, 480.0, 395.0]]
    page.set_viewport_size({"width": 1024, "height": 560})
    F33.open_pdf(page, server, scan(ruled=False), "tarifs.pdf", 1)
    for _ in range(3):
        page.keyboard.press("Control+=")
        page.wait_for_timeout(250)
    assert page.evaluate(UNDER, "Zoom avant")["reached"]   # precondition: the button answers before the tool
    tool(page)
    expect(page.locator(".ia-found")).to_have_count(1, timeout=30000)
    if name == "Quitter":
        page.evaluate("document.getElementById('viewer').scrollTop = 120")
    page.wait_for_timeout(300)
    at = page.evaluate(UNDER, name)
    assert at["under"], "precondition: a frame lies at the place of the button"
    zoom = page.evaluate("Editor.state.zoom")
    page.mouse.click(at["x"], at["y"])
    page.wait_for_timeout(500)
    expect(dialog(page)).to_have_count(0)
    if name == "Zoom avant":
        assert page.evaluate("Editor.state.zoom") > zoom
    else:
        expect(page.locator("#tool-pill")).to_be_hidden()
