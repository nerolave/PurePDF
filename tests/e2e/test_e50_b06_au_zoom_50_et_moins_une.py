"""Step 50, B06 (written by validator t3, ergonomics): at 50 % and below, a required check box or radio button
still empty shows no mark on the page.

Recette 50, point 1: « Un champ obligatoire vide porte une marque visible sur la page ». The mark
is an inset bar of 4 px in --danger on the right side of the box (``.e08f-box.e50-req``); the
input inside keeps ``min-width: 8px; min-height: 8px`` (formulaire.js), so once the box is 8 px
or less (zoom 50 %, 25 % on the form of the tests) the input covers the whole box and the bar is
painted under it: not one pixel of the colour of the mark is left on the screen, in either
theme, while the text fields of the same page keep theirs.

Expected: around the box of ``accord`` (check box) and of ``reponse`` (radio group), the screen
shows pixels of the colour of the mark at 50 %, as it does at 100 %. Any drawing is admitted
(bar, outline, shadow outside the box), as long as it is in the colour of the mark.

Rule of the fix: the mark shows at every zoom allowed (10 % to 800 %) and for every kind of
field, whatever the size of the box and never under its control; the second test checks it
for a text field, a check box and a radio group at 10 %, 25 % and 50 %, in both themes.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e50_pdfs

PANEL = "#panel-form"
PAD = 6

DANGER_JS = """() => {
  const probe = document.createElement('div');
  document.getElementById('app-frame').appendChild(probe);
  probe.style.color = 'var(--danger)';
  const c = getComputedStyle(probe).color.match(/\\d+/g).slice(0, 3).map(Number);
  probe.remove();
  return c;
}"""

BOXES_JS = """(keys) => keys.map((k) => {
  const c = document.querySelector('#form-layer .e08f-field[data-key="' + k + '"]');
  const box = c.closest('.e08f-box') || c;
  const r = box.getBoundingClientRect();
  return {key: k, x: r.x, y: r.y, w: r.width, h: r.height, req: box.classList.contains('e50-req')};
})"""


def _fields(page) -> list:
    return page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")


def _red_pixels(page, box, colour, path) -> int:
    page.screenshot(path=str(path), clip={"x": box["x"] - PAD, "y": box["y"] - PAD,
                                          "width": box["w"] + 2 * PAD, "height": box["h"] + 2 * PAD})
    pm = pymupdf.Pixmap(str(path))
    s, n = pm.samples, pm.n
    return sum(1 for i in range(0, len(s), n) if all(abs(s[i + k] - colour[k]) < 45 for k in range(3)))


def _settle(page):
    page.wait_for_function("document.getElementById('page-image').complete")
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def test_a_required_check_box_and_radio_button_keep_a_visible_mark_at_50_percent(page, ui, tmp_path):
    ui.open_bytes(page, "obligatoires.pdf", e50_pdfs.required_form())
    ui.wait_open(page, "obligatoires.pdf", 2)
    ui.open_task(page, "Formulaire")
    expect(page.locator(PANEL + " [data-key]").first).to_be_attached()
    fields = _fields(page)
    keys = {}
    for f in fields:
        if f["name"] in ("accord", "reponse") and f["page"] == 0:
            keys.setdefault(f["name"], f"{f['page']}:{f['xref']}")
    assert set(keys) == {"accord", "reponse"}, fields
    colour = page.evaluate(DANGER_JS)
    _settle(page)
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    # precondition: at 100 % the method sees the mark of both boxes
    for box in page.evaluate(BOXES_JS, list(keys.values())):
        assert box["req"], box
        assert _red_pixels(page, box, colour, tmp_path / f"100_{box['key'].replace(':', '-')}.png") > 0, box
    for _ in range(2):
        page.get_by_role("button", name="Zoom arrière").click()
    expect(page.locator("#zoom-factor")).to_have_text("50 %")
    _settle(page)
    seen = {}
    for name, key in keys.items():
        box = page.evaluate(BOXES_JS, [key])[0]
        # precondition: the field is still required and empty, so it must be marked
        assert box["req"], box
        seen[name] = _red_pixels(page, box, colour, tmp_path / f"50_{name}.png")
    assert all(seen.values()), f"pixels of the mark at 50 %: {seen}"


def test_every_kind_of_required_field_keeps_a_visible_mark_at_the_smallest_zooms_in_both_themes(
        page, ui, tmp_path):
    ui.open_bytes(page, "obligatoires.pdf", e50_pdfs.required_form())
    ui.wait_open(page, "obligatoires.pdf", 2)
    ui.open_task(page, "Formulaire")
    expect(page.locator(PANEL + " [data-key]").first).to_be_attached()
    keys = {}
    for f in _fields(page):
        if f["name"] in ("nom", "accord", "reponse") and f["page"] == 0:
            keys.setdefault(f["name"], f"{f['page']}:{f['xref']}")
    assert set(keys) == {"nom", "accord", "reponse"}, keys
    missing = []
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        colour = page.evaluate(DANGER_JS)
        for zoom in (0.5, 0.25, 0.1):
            page.evaluate("(z) => Editor.setZoom(z)", zoom)
            expect(page.locator("#zoom-factor")).to_have_text(f"{round(zoom * 100)} %")
            _settle(page)
            for name, key in keys.items():
                box = page.evaluate(BOXES_JS, [key])[0]
                assert box["req"], box
                shot = tmp_path / f"{theme}_{round(zoom * 100)}_{name}.png"
                if not _red_pixels(page, box, colour, shot):
                    missing.append((theme, zoom, name, box["w"], box["h"]))
    assert not missing, f"no pixel of the mark (theme, zoom, field, width, height): {missing}"
