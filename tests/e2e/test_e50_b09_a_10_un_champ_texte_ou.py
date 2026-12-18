"""Step 50, written by validator t5 (ergonomics): at 10 % a required text field or drop-down list
still empty, of the usual height of one line (14 pt), carries no mark on the page.

Its mark is an inset shadow 4 px wide along its right edge (``.e08f-layer .e50-req``,
formulaire.js). An inset shadow is painted inside the border; at 10 % the field is 2 px high
with a border of 1 px top and bottom, so there is nothing left to paint on: not one pixel of the
colour of the mark inside the box, in both themes (probe t5: 0 of 21 pixels; 8 of 64 at 25 %).
The rule of 50/B07 says the mark is visible « at every zoom (10 % to 800 %) », and a check box
of the same page keeps its own at 10 %.

Recette 50, point 1: « Un champ obligatoire vide porte une marque visible sur la page ».
Expected at 10 %, as at 25 %: pixels of the mark inside the box of the required field.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect


class PreconditionError(Exception):
    """The decor of the test is not the one it needs (distinct from the assertion of the defect)."""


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
  const r = c.getBoundingClientRect();
  return {x: r.x, y: r.y, w: r.width, h: r.height, req: c.classList.contains('e50-req')};
}"""


def _form() -> bytes:
    """A required text field and a required drop-down list, one line high, far from each other."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for name, kind, y in (("texte", pymupdf.PDF_WIDGET_TYPE_TEXT, 200),
                          ("liste", pymupdf.PDF_WIDGET_TYPE_COMBOBOX, 400)):
        w = pymupdf.Widget()
        w.field_name = name
        w.field_type = kind
        w.rect = pymupdf.Rect(100, y, 220, y + 14)
        if kind == pymupdf.PDF_WIDGET_TYPE_COMBOBOX:
            w.choice_values = ["Un", "Deux"]
        w.field_flags |= 2
        page.add_widget(w)
    data = doc.tobytes()
    doc.close()
    return data


def _settle(page):
    page.wait_for_function("document.getElementById('page-image').complete")
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _inside(page, box, colour, path) -> int:
    x0, y0 = int(box["x"]), int(box["y"])
    x1, y1 = int(box["x"] + box["w"] + 0.999), int(box["y"] + box["h"] + 0.999)
    page.screenshot(path=str(path), clip={"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0})
    pm = pymupdf.Pixmap(str(path))
    return sum(1 for y in range(pm.height) for x in range(pm.width)
               if all(abs(pm.pixel(x, y)[k] - colour[k]) < 45 for k in range(3)))


def _seen(page, keys, tmp_path, zoom, theme) -> dict:
    page.evaluate("(z) => Editor.setZoom(z)", zoom)
    expect(page.locator("#zoom-factor")).to_have_text(f"{round(zoom * 100)} %")
    _settle(page)
    colour = page.evaluate(DANGER_JS)
    seen = {}
    for name, k in keys.items():
        box = page.evaluate(BOX_JS, k)
        if not box["req"]:
            raise PreconditionError(f"{name} is not marked required-empty at {zoom}: {box}")
        seen[name] = _inside(page, box, colour, tmp_path / f"{theme}_{round(zoom * 100)}_{name}.png")
    return seen


def test_a_required_one_line_field_keeps_its_mark_at_10_percent(page, ui, tmp_path):
    ui.open_bytes(page, "ligne.pdf", _form())
    ui.wait_open(page, "ligne.pdf", 1)
    ui.open_task(page, "Formulaire")
    expect(page.locator("#form-layer .e08f-field[data-key]").nth(1)).to_be_attached()
    fields = page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")
    keys = {f["name"]: f"{f['page']}:{f['xref']}" for f in fields}
    if set(keys) != {"texte", "liste"}:
        raise PreconditionError(keys)
    _settle(page)
    missing = []
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        # precondition: at 25 % the method sees the mark inside each field
        at25 = _seen(page, keys, tmp_path, 0.25, theme)
        if not all(at25.values()):
            raise PreconditionError(f"no pixel of the mark at 25 % ({theme}): {at25}")
        at10 = _seen(page, keys, tmp_path, 0.1, theme)
        missing += [(theme, name) for name, n in at10.items() if not n]
    assert not missing, f"(theme, field) with no pixel of the mark inside its box at 10 %: {missing}"
