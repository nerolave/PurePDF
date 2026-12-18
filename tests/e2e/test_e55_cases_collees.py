"""Step 55, lot C, point 12 (defect 50 B10).

Defect: at 25 %, three check boxes of 12 pt 4 pt apart, the middle one required. A click at the
centre of the required box ticks it; once ticked it loses its mark (e50-req) and its z-index 1, and
the input of its right neighbour, kept 8 px wide at least (step 08, formulaire.js) and so wider than
its own box of a few pixels, covers that centre: the second click ticks the neighbour and the box
aimed at stays ticked.
Expected: the centre of every box reaches its own input at every zoom where the boxes do not
overlap (25 % and up for these), whatever the boxes around;
a box with no close neighbour keeps its input of 8 px at least (step 08), so it stays easy to click.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

NAMES = ("gauche", "obligatoire", "droite")


def _row() -> bytes:
    """One page: three check boxes of 12 pt 4 pt apart, the middle one required, and a lone box
    far from any other."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for name, x0, y0, req in (("gauche", 84, 200, False), ("obligatoire", 100, 200, True),
                              ("droite", 116, 200, False), ("seule", 300, 500, False)):
        w = pymupdf.Widget()
        w.field_name = name
        w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
        w.rect = pymupdf.Rect(x0, y0, x0 + 12, y0 + 12)
        if req:
            w.field_flags |= 2
        page.add_widget(w)
    data = doc.tobytes()
    doc.close()
    return data


def _settle(page):
    page.wait_for_function("document.getElementById('page-image').complete")
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _open(page, ui) -> dict:
    ui.open_bytes(page, "cases.pdf", _row())
    ui.wait_open(page, "cases.pdf", 1)
    ui.open_task(page, "Formulaire")
    expect(page.locator("#form-layer .e08f-field[data-key]").nth(3)).to_be_attached()
    fields = page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")
    keys = {f["name"]: f"{f['page']}:{f['xref']}" for f in fields}
    assert set(keys) == {*NAMES, "seule"}, keys
    _settle(page)
    return keys


def _zoom(page, z):
    page.evaluate("(z) => Editor.setZoom(z)", z)
    expect(page.locator("#zoom-factor")).to_have_text(f"{round(z * 100)} %")
    _settle(page)
    page.evaluate("""() => document.querySelector('#form-layer .e08f-box')
      .scrollIntoView({block: 'center', inline: 'center'})""")
    _settle(page)


def _centre(page, key) -> dict:
    return page.evaluate("""(k) => {
      const c = document.querySelector('#form-layer .e08f-field[data-key="' + k + '"]');
      const r = c.closest('.e08f-box').getBoundingClientRect();
      const x = r.x + r.width / 2, y = r.y + r.height / 2;
      const hit = document.elementFromPoint(x, y);
      return {x, y, hit: hit && hit.dataset ? hit.dataset.key || hit.className : String(hit)};
    }""", key)


def _box(page, key):
    return page.locator(f'#form-layer .e08f-field[data-key="{key}"]')


def test_a_click_at_the_centre_of_a_ticked_required_box_at_25_percent_unticks_it(page, ui):
    keys = _open(page, ui)
    _zoom(page, 0.25)
    # the first click ticks it, the second unticks it, a third ticks it again; no neighbour ticked
    for want in (True, False, True):
        c = _centre(page, keys["obligatoire"])
        page.mouse.click(c["x"], c["y"])
        if want:
            expect(_box(page, keys["obligatoire"])).to_be_checked()
        else:
            expect(_box(page, keys["obligatoire"])).not_to_be_checked()
        for name in ("gauche", "droite"):
            expect(_box(page, keys[name])).not_to_be_checked()


def test_the_centre_of_every_box_reaches_its_own_input_at_every_zoom_ticked_or_not(page, ui):
    keys = _open(page, ui)
    wrong = []
    for ticked in (False, True):
        if ticked:
            _zoom(page, 1)
            _box(page, keys["obligatoire"]).check()
            expect(_box(page, keys["obligatoire"])).to_be_checked()
        # at 10 % these boxes are drawn 2 px wide (their borders) 1.6 px apart: they overlap, and no
        # rule can give each its own centre
        for z in (0.25, 0.5, 1, 4):
            _zoom(page, z)
            for name in NAMES:
                c = _centre(page, keys[name])
                if c["hit"] != keys[name]:
                    wrong.append((ticked, z, name, c["hit"]))
    assert not wrong, f"(required box ticked, zoom, box aimed at, element hit at its centre): {wrong}"


def test_a_box_without_a_close_neighbour_keeps_an_input_of_8_px_at_25_percent(page, ui):
    keys = _open(page, ui)
    _zoom(page, 0.25)
    size = _box(page, keys["seule"]).bounding_box()
    assert size["width"] >= 8 and size["height"] >= 8, size
