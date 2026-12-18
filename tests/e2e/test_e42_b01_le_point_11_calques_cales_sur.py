"""Step 42, B01: the point 11 of the recette, the layers stay on the image of their page.

Since step 42 an operation that declares other pages keeps #page-image as it is (no new request,
no new load of the image by the browser). The layers drawn over the page must still lie on it:

* an open case of « Texte » (overlay.js, step 21), placed from #page-image;
* a text field of a form (formulaire.js, step 08), placed from #page-image;
* the zones of the links (liens.js, step 38), in the slot of their page;
* with two pages side by side (deuxpages.js, step 36), on the current page and on its neighbour.

Each layer is measured against the box of the image of its page, before and after an operation
on another page, within one pixel. The operations are made by the engine in the process of the
test server, declaring their pages (``document.apply(..., pages=[k])``) as the routes do since
phase C of the step, then the page reads the document again (``Editor.refresh``):

* a mark drawn on a page far from the view (nothing of the layout moves);
* the neighbour of the row turned by a quarter (its place changes size: the row of the current
  page is laid out anew, while #page-image keeps its image).
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from test_e36_deux_pages import WIDE, settle, side_by_side, two_pages

import test_e19_texte_reeditable as T

W, H = 595, 842
PAGES = 6
FIELD = (100, 200, 300, 230)        # unrotated points of the text field on page 0
LINK = (100, 600, 300, 640)         # unrotated points of the link on pages 0 and 1


def layered_pdf() -> bytes:
    doc = pymupdf.open()
    for n in range(PAGES):
        p = doc.new_page(width=W, height=H)
        p.insert_text((60, 80), f"Page {n + 1}", fontsize=28)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "nom"
    w.rect = pymupdf.Rect(*FIELD)
    w.field_value = "Alice"
    doc[0].add_widget(w)
    for n in (0, 1):
        doc[n].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(*LINK), "page": 4})
    data = doc.tobytes()
    doc.close()
    return data


# each layer, as its box minus the box of the image of its page, in CSS pixels; and the image box
_MEASURE = """() => {
  const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; };
  const rel = (e, img) => { const a = box(e), b = box(img); return [a[0] - b[0], a[1] - b[1], a[2], a[3], b[2], b[3]]; };
  const img = document.getElementById('page-image');
  const readOf = (n) => document.querySelector('.page-slot[data-page="' + n + '"] > img.page-read');
  const zone = (n) => document.querySelector('.page-slot[data-page="' + n + '"] .e38-zone');
  const word = (n) => document.querySelector('.page-slot[data-page="' + n + '"] > .sel-layer .sel-w');
  const caseEl = [...document.querySelectorAll('.e21-case')].find((c) => !c.hidden && c.getClientRects().length);
  const field = document.querySelector('#form-layer .e08f-field');
  return {
    current: Editor.state.page,
    image: box(img),
    caseOn: caseEl ? rel(caseEl, img) : null,
    field: field ? rel(field, img) : null,
    link0: zone(0) && Editor.state.page === 0 ? rel(zone(0), img) : null,
    link1: zone(1) && readOf(1) ? rel(zone(1), readOf(1)) : null,
    word0: word(0) && Editor.state.page === 0 ? rel(word(0), img) : null,
    word1: word(1) && readOf(1) ? rel(word(1), readOf(1)) : null,
  };
}"""


def measure(page) -> dict:
    return page.evaluate(_MEASURE)


def expected_field(image) -> list[float]:
    s = image[2] / W
    return [FIELD[0] * s, FIELD[1] * s, (FIELD[2] - FIELD[0]) * s, (FIELD[3] - FIELD[1]) * s]


def expected_link(width) -> list[float]:
    s = width / W
    return [LINK[0] * s, LINK[1] * s, (LINK[2] - LINK[0]) * s, (LINK[3] - LINK[1]) * s]


def close(a, b, tol=1.0) -> bool:
    return a is not None and b is not None and len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def on_image(m, link1: bool = True) -> list[str]:
    """Every layer that does not lie on the image of its page, within one pixel (the link of
    page 1 at its unrotated place when `link1`, inside its image otherwise)."""
    bad = []
    if not close(m["field"][:4], expected_field(m["image"])):
        bad.append(f"field {m['field']} wanted {expected_field(m['image'])}")
    if not close(m["link0"][:4], expected_link(m["image"][2])):
        bad.append(f"link of page 0 {m['link0']} wanted {expected_link(m['image'][2])}")
    l1 = m["link1"]
    if l1 is None:
        bad.append("no link layer on page 1")
    elif link1 and not close(l1[:4], expected_link(l1[4])):
        bad.append(f"link of page 1 {l1} wanted {expected_link(l1[4])}")
    elif not (l1[0] >= -1 and l1[1] >= -1 and l1[0] + l1[2] <= l1[4] + 1 and l1[1] + l1[3] <= l1[5] + 1):
        bad.append(f"link of page 1 out of its image {l1}")
    return bad


def ready(page, words: bool = False) -> None:
    """The image shown and loaded, the field and both link layers drawn (and the words of the
    text layer of « Sélectionner » on both pages when `words`), the moves settled."""
    page.wait_for_function("""(words) => { const i = document.getElementById('page-image');
      return i.complete && i.naturalWidth > 0
        && document.querySelector('#form-layer .e08f-field')
        && document.querySelector('.page-slot[data-page="0"] .e38-zone')
        && document.querySelector('.page-slot[data-page="1"] .e38-zone')
        && document.querySelector('.page-slot[data-page="1"] > img.page-read[src]')
        && (!words || (document.querySelector('.page-slot[data-page="0"] > .sel-layer[data-rev="' + Editor.state.doc.revision + '"] .sel-w')
                       && document.querySelector('.page-slot[data-page="1"] > .sel-layer[data-rev="' + Editor.state.doc.revision + '"] .sel-w'))); }""",
        arg=words, timeout=20000)
    settle(page)


def setup(page, ui, with_case: bool = True) -> dict:
    page.set_viewport_size(WIDE)
    ui.open_bytes(page, "calques42.pdf", layered_pdf())
    ui.wait_open(page, "calques42.pdf", PAGES)
    two_pages(page)
    assert side_by_side(page, 0, 1)
    if not with_case:
        # « Sélectionner », the tool when no other is: its text layer on both pages
        ready(page, words=True)
        m = measure(page)
        assert m["current"] == 0 and m["word0"] is not None and m["word1"] is not None, m
        assert on_image(m) == [], on_image(m)
        return m
    # a case of « Texte » open on page 0, its text typed
    button = ui.command(page, "Texte")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    T._click_at(page, 0.5, 0.45)
    expect(page.locator(".e21-case")).to_have_count(1)
    page.locator(".e21-case").get_by_label(T.AREA).press_sequentially("Calque")
    ready(page)
    m = measure(page)
    assert m["current"] == 0 and m["caseOn"] is not None, m
    assert on_image(m) == [], on_image(m)
    return m


def operate(page, label: str, fn, k: int, words: bool = False) -> None:
    src = page.evaluate("document.getElementById('page-image').getAttribute('src')")
    rev = page.evaluate("Editor.state.doc.revision")
    document.apply(label, fn, pages=[k])
    page.evaluate("Editor.refresh()")
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=rev)
    ready(page, words)
    # the operation kept the image of the current page: no new request for it
    assert page.evaluate("document.getElementById('page-image').getAttribute('src')") == src


def drift(before, after) -> list[str]:
    """Each layer whose place against its image moved by more than one pixel."""
    out = []
    for key in ("caseOn", "field", "link0", "link1"):
        if not close(before[key], after[key]):
            out.append(f"{key}: {before[key]} -> {after[key]}")
    return out


def test_the_layers_stay_on_their_image_after_a_mark_on_a_page_far_from_the_view(page, ui):
    before = setup(page, ui)

    def mark(d):
        d[4].draw_rect(pymupdf.Rect(100, 300, 400, 500), color=(1, 0, 0), fill=(1, 0, 0))
    operate(page, "e42_b01_mark", mark, 4)
    after = measure(page)
    assert drift(before, after) + on_image(after) == []


def test_the_layers_stay_on_their_image_after_the_neighbour_of_the_row_is_turned(page, ui):
    before = setup(page, ui)
    operate(page, "e42_b01_turn", lambda d: d[1].set_rotation((d[1].rotation + 90) % 360), 1)
    after = measure(page)
    # the neighbour now lies across: its place changed, the current page kept its image
    turned = page.evaluate("Editor.state.doc.pages[1]")
    assert turned["width"] > turned["height"], turned
    problems = on_image(after, link1=False)
    # the case keeps its place on the image of page 0, the field and the link of page 0 too
    for key in ("caseOn", "field", "link0"):
        if not close(before[key], after[key]):
            problems.append(f"{key}: {before[key]} -> {after[key]}")
    assert problems == [], (before["image"], after["image"], problems)


def test_the_words_of_the_selection_stay_on_their_image_after_the_neighbour_is_turned(page, ui):
    before = setup(page, ui, with_case=False)
    operate(page, "e42_b01_turn", lambda d: d[1].set_rotation((d[1].rotation + 90) % 360), 1, words=True)
    after = measure(page)
    problems = on_image(after, link1=False)
    for key in ("field", "link0", "word0"):
        if not close(before[key], after[key]):
            problems.append(f"{key}: {before[key]} -> {after[key]}")
    w1 = after["word1"]
    if not (w1 and w1[0] >= -1 and w1[1] >= -1 and w1[0] + w1[2] <= w1[4] + 1 and w1[1] + w1[3] <= w1[5] + 1):
        problems.append(f"word of page 1 out of its image {w1}")
    assert problems == [], (before["image"], after["image"], problems)
