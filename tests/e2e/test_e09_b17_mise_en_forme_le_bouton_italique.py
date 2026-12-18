"""Step 09, style pass of lot B1: the button "Italique" of the formatting panel is not drawn in
the face of the mock-up.

Mock-up (src/B.html, state #edition, capture B-clair-edition.png): the button is
``<button title="Italique" style="font-style:italic;font-family:Georgia,serif">I</button>``, a
serif I with its two bars, leaning.
The application: the same button is the I of the interface face ("Segoe UI Variable Text"),
italic: a bare leaning stroke, read as a slash between G and S.

Expected: the first face of the button "Italique" and its style are those of the mock-up.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_FACE = """(el) => {
  const cs = getComputedStyle(el);
  return {face: cs.fontFamily.split(',')[0].replace(/"/g, '').trim(), style: cs.fontStyle, letter: el.textContent.trim()};
}"""


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def test_italic_button_is_drawn_in_the_face_of_the_mockup(page, ui, browser, server):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    page.locator('.thumb[data-page="0"] .sheet').click()
    ui.command(page, "Modifier le paragraphe").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(300)
    _on_page(page, 200, 150)
    page.wait_for_selector("#panel-slot[role=toolbar]")
    button = page.locator("#panel-slot").get_by_role("button", name="Italique", exact=True)
    assert button.count() == 1 and button.is_visible(), "precondition: the panel shows the button Italique"
    got = button.evaluate(_FACE)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "edition", "clair")
        want = mock.locator('.panel .pview:not([hidden]) button[aria-label="Italique"]').evaluate(_FACE)
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want == {"face": "Georgia", "style": "italic", "letter": "I"}, want
    assert got == want, f"button Italique: application {got}, mock-up {want}"
