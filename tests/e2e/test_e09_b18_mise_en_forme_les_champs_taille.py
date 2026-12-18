"""Step 09, style pass of lot B1: in the formatting panel, the fields "Taille" and "Interligne"
show nothing when the keyboard focus is on them.

Recipe point 16: "le focus visible". Mock-up (src/B.html):
``:focus-visible{outline:2px solid var(--accent);outline-offset:2px}`` and, for a field,
``.in.is-focus{box-shadow:inset 0 0 0 2px var(--accent)}``: the control that holds the keyboard
focus wears a ring in the accent colour.
The application: reached by Tab, the inputs ``#e07-f3`` (Taille) and ``#e07-f4`` (Interligne)
match ``:focus-visible`` but have no outline and no shadow, and their box ``.stepper`` keeps its
resting look (``.stepper .e07-num{box-shadow:none}`` wins over the ring of the fields of the
panel, and ``.stepper`` has no rule for a focused child, where ``.dd`` has one): nothing tells
where the focus is.

Expected: with the keyboard focus on each of the two fields, the field or its box differs from
its resting look (outline or shadow), whatever the way the ring is drawn.
"""

from __future__ import annotations

import pytest

import test_e09_captures_aide as aide

_LOOK = """(id) => {
  const el = document.getElementById(id);
  if (!el) return null;
  return [el, el.parentElement].map((e) => {
    const cs = getComputedStyle(e);
    const outline = cs.outlineStyle === 'none' || parseFloat(cs.outlineWidth) === 0 ? 'no outline'
      : cs.outlineWidth + ' ' + cs.outlineStyle + ' ' + cs.outlineColor;
    return outline + ' / shadow ' + cs.boxShadow;
  });
}"""

_ACTIVE = """() => {
  const el = document.activeElement, cs = getComputedStyle(el);
  return {id: el.id, visible: el.matches(':focus-visible'), style: cs.outlineStyle, width: cs.outlineWidth};
}"""


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


@pytest.mark.parametrize("field, name", [("e07-f3", "Taille"), ("e07-f4", "Interligne")])
def test_keyboard_focus_shows_on_the_size_and_leading_fields(page, ui, browser, server, field, name):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    page.locator('.thumb[data-page="0"] .sheet').click()
    ui.command(page, "Modifier le paragraphe").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(300)
    _on_page(page, 200, 150)
    page.wait_for_selector("#panel-slot[role=toolbar]")
    page.mouse.move(1, 300)
    page.wait_for_timeout(300)
    resting = page.evaluate(_LOOK, field)
    assert resting is not None, f"precondition: the panel shows the field {name}"
    page.locator("#e07-f2").focus()
    active = {}
    for _ in range(24):
        page.keyboard.press("Tab")
        page.wait_for_timeout(80)
        active = page.evaluate(_ACTIVE)
        if active["id"] == field:
            break
    assert active.get("id") == field and active["visible"], f"precondition: Tab reaches the field {name}: {active}"
    focused = page.evaluate(_LOOK, field)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "edition", "clair")
        mock.keyboard.press("Tab")
        want = mock.evaluate(_ACTIVE)
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want["visible"] and want["style"] == "solid" and want["width"] == "2px", want
    assert focused != resting, (
        f"field {name} with the keyboard focus: the field and its box look as at rest "
        f"(field: {focused[0]}; box: {focused[1]}); the mock-up rings the focused control "
        f"({want['width']} {want['style']} in the accent colour)")
