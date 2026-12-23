"""Step 50, written by validator t5 (ergonomics), B08 (known, minor): a required box still empty
comes above its neighbours in the layer (``.e08f-layer .e50-req { z-index: 1 }``, formulaire.js).
At 25 % and below two check boxes 4 pt apart are only about 1 px apart, and the outline of 2 px
drawn outside the field aimed at (amber, class ``e46-on``, step 46, the same as the outline of
focus) reaches into the box of its required neighbour; that box, painted above it, covers that
part of the outline. Measured by probe t5 at 25 %: 6 pixels of the accent on the side toward the
required box instead of 24 without the flag « required », 33 against 51 all round.

Recette 50, point 1: the mark is « distincte de la mise en valeur du champ visé (étape 46) »;
point 4: the mark changes nothing else. Expected: the outline of the field aimed at keeps, at
25 % and 10 %, as many pixels of the accent as when its neighbour is not required.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from bandeaux import close_banners


class PreconditionError(Exception):
    """The decor of the test is not the one it needs (distinct from the assertion of the defect)."""


ACCENT_JS = """() => {
  const probe = document.createElement('div');
  document.getElementById('app-frame').appendChild(probe);
  probe.style.color = 'var(--accent)';
  const c = getComputedStyle(probe).color.match(/\\d+/g).slice(0, 3).map(Number);
  probe.remove();
  return c;
}"""

BOX_JS = """(k) => {
  const c = document.querySelector('#form-layer .e08f-field[data-key="' + k + '"]');
  const box = c.closest('.e08f-box') || c;
  const r = box.getBoundingClientRect();
  return {x: r.x, y: r.y, w: r.width, h: r.height, req: box.classList.contains('e50-req'),
          on: box.classList.contains('e46-on')};
}"""


def _row(required: bool) -> bytes:
    """A check box « obligatoire » at 100-112 pt, written first, and « voisine », not required,
    4 pt to its right, written after it (so, without z-index, painted above it)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for name, x0, req in (("obligatoire", 100, required), ("voisine", 116, False)):
        w = pymupdf.Widget()
        w.field_name = name
        w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
        w.rect = pymupdf.Rect(x0, 200, x0 + 12, 212)
        if req:
            w.field_flags |= 2
        page.add_widget(w)
    data = doc.tobytes()
    doc.close()
    return data


def _settle(page):
    page.wait_for_function("document.getElementById('page-image').complete")
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _accent_left_of(page, box, colour, path) -> int:
    """Pixels of the accent in the 5 px column around the left edge of the box (its outline of
    2 px on the side toward the required box)."""
    clip = {"x": int(box["x"]) - 3, "y": int(box["y"]) - 3, "width": 5, "height": int(box["h"]) + 7}
    page.screenshot(path=str(path), clip=clip)
    pm = pymupdf.Pixmap(str(path))
    return sum(1 for y in range(pm.height) for x in range(pm.width)
               if all(abs(pm.pixel(x, y)[k] - colour[k]) < 45 for k in range(3)))


def _measure(page, ui, tmp_path, required: bool) -> dict:
    name = "obligatoire.pdf" if required else "temoin.pdf"
    ui.open_bytes(page, name, _row(required))
    ui.wait_open(page, name, 1)
    task = page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Formulaire", exact=True)
    if task.get_attribute("aria-pressed") != "true":
        ui.open_task(page, "Formulaire")
    expect(page.locator("#form-layer .e08f-field[data-key]").nth(1)).to_be_attached()
    fields = page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")
    keys = {f["name"]: f"{f['page']}:{f['xref']}" for f in fields}
    if set(keys) != {"obligatoire", "voisine"}:
        raise PreconditionError(keys)
    close_banners(page)  # over the boxes at 10 % (step 85)
    colour = page.evaluate(ACCENT_JS)
    seen = {}
    for zoom in (0.25, 0.1):
        page.evaluate("(z) => Editor.setZoom(z)", zoom)
        expect(page.locator("#zoom-factor")).to_have_text(f"{round(zoom * 100)} %")
        page.locator(f'#form-layer .e08f-field[data-key="{keys["voisine"]}"]').focus()
        _settle(page)
        near = page.evaluate(BOX_JS, keys["voisine"])
        req = page.evaluate(BOX_JS, keys["obligatoire"])
        # the decor: the neighbour is the field aimed at, the other box carries the flag or not
        if not near["on"] or near["req"] or req["req"] != required:
            raise PreconditionError((zoom, near, req))
        seen[zoom] = _accent_left_of(page, near, colour, tmp_path / f"{name}_{round(zoom * 100)}.png")
    return seen


def test_the_outline_of_a_field_aimed_at_is_not_covered_by_a_close_required_box(page, ui, tmp_path):
    control = _measure(page, ui, tmp_path, required=False)
    # precondition: without the flag « required », the outline shows on the side toward the other box
    if not all(control.values()):
        raise PreconditionError(f"no pixel of the outline without a required box: {control}")
    seen = _measure(page, ui, tmp_path, required=True)
    lost = {z: (control[z], seen[z]) for z in control if seen[z] < control[z]}
    assert not lost, ("pixels of the amber outline of the field aimed at, on the side of its required "
                      f"neighbour (without the flag, with it), by zoom: {lost}")
