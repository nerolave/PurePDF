"""Step 50, written by validator t4 (ergonomics), regression of B06: the mark of a required check box
still empty is a shadow of 4 px outside its right side (``.e08f-layer .e50-req``, formulaire.js), the
bar inside being covered by the input at 50 % and below. When another box stands just to its
right (two check boxes 4 pt apart, as in a row of a table), the shadow falls on that neighbour:

* if the neighbour comes later in the layer, its opaque box paints over the shadow, and at 50 % not
  one pixel of the colour of the mark is left around the required box (the symptom of B06);
* if the neighbour comes earlier, the red bar is painted inside the neighbour, a box that is not
  required, while the required box itself shows none: the page says the wrong box is required.

Recette 50, point 1: « Un champ obligatoire vide porte une marque visible sur la page ».
Expected at 50 %, as at 100 %: pixels of the mark around the required box, and none inside the box
of its neighbour, which is not required.

Rule of the fix (50/B07, closes the family of B06): the mark of a required empty field is painted
inside the box of the field and above its control, never outside the box; so no neighbour covers
it, it never falls on a neighbour, and no control hides it. The last test holds a required box
between two boxes 4 pt away on each side, at 10 %, 25 %, 50 %, 100 % and 400 % in both themes:
pixels of the mark inside the required box, not one outside it; a click on the mark still ticks it.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

PAD = 6

DANGER_JS = """() => {
  const probe = document.createElement('div');
  document.getElementById('app-frame').appendChild(probe);
  probe.style.color = 'var(--danger)';
  const c = getComputedStyle(probe).color.match(/\\d+/g).slice(0, 3).map(Number);
  probe.remove();
  return c;
}"""

BOX_JS = """(k) => {
  const c = document.querySelector('#form-layer .e08f-field[data-key="' + k + '"]');
  const box = c.closest('.e08f-box') || c;
  const r = box.getBoundingClientRect();
  return {x: r.x, y: r.y, w: r.width, h: r.height, req: box.classList.contains('e50-req')};
}"""


def _row(required_first: bool) -> bytes:
    """One page, a required check box at 100-112 pt and a box not required 4 pt to its right;
    ``required_first`` says which one is written first in the page (and so in the layer)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)

    def add(name, x0, req):
        w = pymupdf.Widget()
        w.field_name = name
        w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
        w.rect = pymupdf.Rect(x0, 200, x0 + 12, 212)
        if req:
            w.field_flags |= 2
        page.add_widget(w)

    if required_first:
        add("obligatoire", 100, True)
        add("voisine", 116, False)
    else:
        add("voisine", 116, False)
        add("obligatoire", 100, True)
    data = doc.tobytes()
    doc.close()
    return data


def _keys(page) -> dict:
    fields = page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")
    return {f["name"]: f"{f['page']}:{f['xref']}" for f in fields}


def _red(page, clip, colour, path) -> int:
    page.screenshot(path=str(path), clip=clip)
    pm = pymupdf.Pixmap(str(path))
    s, n = pm.samples, pm.n
    return sum(1 for i in range(0, len(s), n) if all(abs(s[i + k] - colour[k]) < 45 for k in range(3)))


def _around(b) -> dict:
    return {"x": b["x"] - PAD, "y": b["y"] - PAD, "width": b["w"] + 2 * PAD, "height": b["h"] + 2 * PAD}


def _inside(b) -> dict:
    return {"x": b["x"], "y": b["y"], "width": b["w"], "height": b["h"]}


def _settle(page):
    page.wait_for_function("document.getElementById('page-image').complete")
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _open(page, ui, required_first):
    ui.open_bytes(page, "rangee.pdf", _row(required_first))
    ui.wait_open(page, "rangee.pdf", 1)
    ui.open_task(page, "Formulaire")
    expect(page.locator("#form-layer .e08f-field[data-key]").nth(1)).to_be_attached()
    keys = _keys(page)
    assert set(keys) == {"obligatoire", "voisine"}, keys
    _settle(page)
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    return keys, page.evaluate(DANGER_JS)


def test_a_required_box_followed_by_a_close_neighbour_keeps_its_mark_at_50_percent(page, ui, tmp_path):
    keys, colour = _open(page, ui, required_first=True)
    req = page.evaluate(BOX_JS, keys["obligatoire"])
    assert req["req"], req
    # precondition: at 100 % the method sees the mark of the required box
    assert _red(page, _around(req), colour, tmp_path / "100.png") > 0, req
    page.evaluate("() => Editor.setZoom(0.5)")
    expect(page.locator("#zoom-factor")).to_have_text("50 %")
    _settle(page)
    req = page.evaluate(BOX_JS, keys["obligatoire"])
    assert req["req"], req
    seen = _red(page, _around(req), colour, tmp_path / "50.png")
    assert seen > 0, f"no pixel of the mark around the required box at 50 %: {req}"


def test_the_mark_of_a_required_box_is_not_painted_inside_its_neighbour_at_50_percent(page, ui, tmp_path):
    keys, colour = _open(page, ui, required_first=False)
    near = page.evaluate(BOX_JS, keys["voisine"])
    assert not near["req"], near
    # precondition: at 100 % the box that is not required carries no pixel of the mark
    assert _red(page, _inside(near), colour, tmp_path / "100.png") == 0, near
    page.evaluate("() => Editor.setZoom(0.5)")
    expect(page.locator("#zoom-factor")).to_have_text("50 %")
    _settle(page)
    near = page.evaluate(BOX_JS, keys["voisine"])
    req = page.evaluate(BOX_JS, keys["obligatoire"])
    assert req["req"] and not near["req"], (req, near)
    inside_near = _red(page, _inside(near), colour, tmp_path / "50_voisine.png")
    inside_req = _red(page, _inside(req), colour, tmp_path / "50_obligatoire.png")
    assert inside_near == 0, (f"the box that is not required shows {inside_near} pixels of the mark at 50 %, "
                              f"the required one {inside_req}")


def _between() -> bytes:
    """One page, a required check box at 100-112 pt with a box not required 4 pt away on each side;
    the left one is written before it in the page, the right one after it."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for name, x0, req in (("gauche", 84, False), ("obligatoire", 100, True), ("droite", 116, False)):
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


def _split(page, box, colour, path) -> tuple:
    """Pixels of the colour of the mark inside the box of the field (rounded outwards to whole
    pixels) and outside it, in a margin of PAD pixels all round."""
    x0, y0 = int(box["x"]) - PAD, int(box["y"]) - PAD
    x1, y1 = int(box["x"] + box["w"] + 0.999) + PAD, int(box["y"] + box["h"] + 0.999) + PAD
    page.screenshot(path=str(path), clip={"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0})
    pm = pymupdf.Pixmap(str(path))
    bx0, by0 = int(box["x"]) - x0, int(box["y"]) - y0
    bx1, by1 = int(box["x"] + box["w"] + 0.999) - x0, int(box["y"] + box["h"] + 0.999) - y0
    inside = outside = 0
    for y in range(pm.height):
        for x in range(pm.width):
            p = pm.pixel(x, y)
            if all(abs(p[k] - colour[k]) < 45 for k in range(3)):
                if bx0 <= x < bx1 and by0 <= y < by1:
                    inside += 1
                else:
                    outside += 1
    return inside, outside


def test_a_required_box_between_two_close_neighbours_keeps_its_mark_inside_its_box_at_every_zoom(
        page, ui, tmp_path):
    ui.open_bytes(page, "rangee3.pdf", _between())
    ui.wait_open(page, "rangee3.pdf", 1)
    ui.open_task(page, "Formulaire")
    expect(page.locator("#form-layer .e08f-field[data-key]").nth(2)).to_be_attached()
    keys = _keys(page)
    assert set(keys) == {"gauche", "obligatoire", "droite"}, keys
    _settle(page)
    wrong = []
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        colour = page.evaluate(DANGER_JS)
        for zoom in (0.1, 0.25, 0.5, 1, 4):
            page.evaluate("(z) => Editor.setZoom(z)", zoom)
            expect(page.locator("#zoom-factor")).to_have_text(f"{round(zoom * 100)} %")
            _settle(page)
            # at 400 % the row lies beyond the viewport: bring the required box and its margin in sight
            page.evaluate("""(k) => document.querySelector('#form-layer .e08f-field[data-key="' + k + '"]')
              .closest('.e08f-box').scrollIntoView({block: 'center', inline: 'center'})""", keys["obligatoire"])
            _settle(page)
            req = page.evaluate(BOX_JS, keys["obligatoire"])
            assert req["req"], req
            for name in ("gauche", "droite"):
                assert not page.evaluate(BOX_JS, keys[name])["req"], name
            inside, outside = _split(page, req, colour, tmp_path / f"{theme}_{round(zoom * 100)}.png")
            if not inside or outside:
                wrong.append((theme, zoom, inside, outside, round(req["w"], 2)))
    assert not wrong, f"(theme, zoom, pixels of the mark inside, outside, width of the box): {wrong}"
    # the mark takes no click: a click on it, at the right edge of the input, still ticks the box
    page.evaluate("() => Editor.setZoom(1)")
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    _settle(page)
    box = page.locator(f'#form-layer .e08f-field[data-key="{keys["obligatoire"]}"]')
    r = box.bounding_box()
    page.mouse.click(r["x"] + r["width"] - 1, r["y"] + r["height"] / 2)
    expect(box).to_be_checked()
