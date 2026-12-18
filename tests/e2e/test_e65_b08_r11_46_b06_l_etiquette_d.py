"""Step 65, B08 (recipe point 11, origin 46/B06): the tag of a field placed just under another
does not cover the value of the field above.

The tag with the name of the field aimed at sits above that field (step 46, point 3). In the
fixture kinds_pdf, « remarque » starts 10 points under « nom »: aiming at « remarque », the tag
reached into the box of « nom », over the bottom of what is typed there (not measured to the pixel
at step 46). Expected: the tag of « remarque » lies on no part of the box of « nom », at the zooms
the page offers by its buttons, while « nom » holds a value.
"""

from __future__ import annotations

from fixtures import e08_formulaires_pdfs as f
from test_e46_champ_vise import _key, _open, _page_ctl, _settle

OVER = """([tagSel, key]) => {
  const t = document.querySelector(tagSel);
  if (!t || t.hidden || !t.getClientRects().length) return null;
  const c = document.querySelector('#form-layer [data-key="' + key + '"]');
  const a = t.getBoundingClientRect(), b = c.getBoundingClientRect();
  const x = Math.min(a.right, b.right) - Math.max(a.left, b.left);
  const y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  return {tag: [a.left, a.top, a.right, a.bottom], above: [b.left, b.top, b.right, b.bottom],
          overlap: x > 0.5 && y > 0.5 ? [x, y] : null, text: t.textContent};
}"""


def test_the_tag_of_remarque_does_not_cover_the_value_of_nom(page, ui):
    _open(page, ui, f.kinds_pdf())
    nom, remarque = _key(page, "nom"), _key(page, "remarque")
    _page_ctl(page, nom).fill("Jean Dupont-Durand")
    seen = []
    for step in range(3):
        _page_ctl(page, remarque).focus()
        _settle(page)
        got = page.evaluate(OVER, [".e46-tag", nom])
        assert got and got["text"] == "remarque", got   # precondition: the tag of « remarque » shown
        zoom = page.evaluate("Editor.state.zoom")
        if got["overlap"]:
            seen.append((zoom, got))
        page.locator("#btn-zoom-in").click()
        page.wait_for_function("(z) => Editor.state.zoom !== z", arg=zoom)
        page.wait_for_function("document.getElementById('page-image').complete")
    assert seen == [], f"the tag of « remarque » covers the box of « nom »: {seen}"
