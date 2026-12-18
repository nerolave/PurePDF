"""Step 65, ergonomics validator t1: in a column of three text fields close together, the tag of
the middle field still covers the value of the field above.

Close to B08 (46/B06), fixed by this step for a field with a free side: formulaire.js puts the tag
under the field when above it would cover another field, but only when under covers strictly less.
With a field just above and a field just below (a column « Nom », « Prénom », « Adresse », the
common layout of a form), both sides cover as much, so the tag stays above and hides the value
typed in the field above, the very case of B08. Expected: the tag of the middle field does not
cover the box of the field above (it may cover the empty field below, or go elsewhere).
"""

from __future__ import annotations

import pymupdf

from test_e46_champ_vise import _key, _open, _page_ctl, _settle
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

OVER = """([key]) => {
  const t = document.querySelector('.e46-tag');
  if (!t || t.hidden || !t.getClientRects().length) return null;
  const c = document.querySelector('#form-layer [data-key="' + key + '"]');
  const a = t.getBoundingClientRect(), b = (c.closest('.e08f-box') || c).getBoundingClientRect();
  const x = Math.min(a.right, b.right) - Math.max(a.left, b.left);
  const y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  return {tag: [a.left, a.top, a.right, a.bottom], above: [b.left, b.top, b.right, b.bottom],
          overlap: x > 0.5 && y > 0.5 ? [x, y] : null, text: t.textContent};
}"""


def _column() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("nom", "prenom", "adresse")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        top = 100 + i * 24
        w.rect = pymupdf.Rect(72, top, 320, top + 20)
        page.add_widget(w)
    return doc.tobytes()


def test_the_tag_of_the_middle_field_does_not_cover_the_field_above(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    _open(page, ui, _column())
    nom, prenom = _key(page, "nom"), _key(page, "prenom")
    _page_ctl(page, nom).fill("Jean Dupont-Durand")
    _page_ctl(page, prenom).focus()
    _settle(page)
    page.wait_for_timeout(200)
    got = page.evaluate(OVER, [nom])
    assert got and got["text"] == "prenom", f"precondition: the tag of « prenom » is shown: {got}"
    assert got["overlap"] is None, f"the tag of « prenom » covers the box of « nom », typed in: {got}"
