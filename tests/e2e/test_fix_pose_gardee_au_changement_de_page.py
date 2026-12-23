"""Review of the page, finding 2: a signature being placed and the marks of « Cocher » not yet
written vanished when another page became the current page.

Since the column of pages, the current page follows the most visible page once a scroll stops.
The block of a signature (a drawn one lives only in the page) and the marks of « Cocher » were
closed by that change of page: scrolling down to see the place of the signature lost it.

Expected, as for the cases of « Texte »: what was placed and not validated stays on its own
page, at its place, whatever page is the current one, and is written to that page.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs
from fixtures import e08_cocher_pdfs as fc

BLOCK = ".e03-image"
MARK = ".e08c-mark"

# Where `selector` lies over the slot of page `n`: its corner and size, as fractions of the slot.
ON_SLOT_JS = """([selector, n]) => {
  const el = document.querySelector(selector);
  const slot = document.querySelector('.page-slot[data-page="' + n + '"]');
  if (!el || !slot || el.hidden) return null;
  const r = el.getBoundingClientRect(), s = slot.getBoundingClientRect();
  if (!r.width || !r.height) return null;
  return [(r.left - s.left) / s.width, (r.top - s.top) / s.height, r.width / s.width, r.height / s.height];
}"""


def _scroll_to_page(page, n):
    """Turn the wheel over the page until page `n` (0 based) fills the view, and let it settle."""
    box = page.locator("#viewer").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    delta = page.evaluate(
        "(n) => document.querySelector('.page-slot[data-page=\"' + n + '\"]').offsetTop"
        " - document.getElementById('viewer').scrollTop", n)
    page.mouse.wheel(0, delta)
    page.wait_for_function(f"Editor.state.page === {n}")
    page.wait_for_timeout(300)


def _close(a, b, tolerance=0.004):
    return a is not None and b is not None and all(abs(x - y) <= tolerance for x, y in zip(a, b))


def _draw_signature(page, ui):
    dialog = ui.signature_tab(page, "Dessiner")
    canvas = dialog.get_by_label("Cadre de dessin")
    box = canvas.bounding_box()
    points = [(0.1, 0.5), (0.3, 0.3), (0.5, 0.6), (0.7, 0.4), (0.9, 0.5)]
    xs = [(box["x"] + box["width"] * px, box["y"] + box["height"] * py) for px, py in points]
    page.mouse.move(*xs[0])
    page.mouse.down()
    for x, y in xs[1:]:
        page.mouse.move(x, y, steps=4)
    page.mouse.up()
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)
    expect(page.locator(BLOCK)).to_be_visible()


def test_a_drawn_signature_being_placed_survives_a_scroll_to_the_next_page(page, ui, tmp_path):
    ui.open_bytes(page, "signature.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "signature.pdf", 3)
    _draw_signature(page, ui)
    before = page.evaluate(ON_SLOT_JS, [BLOCK, 0])
    assert before is not None
    _scroll_to_page(page, 1)
    # the block is still there, on its own page, where it was put
    expect(page.locator(BLOCK)).to_have_count(1)
    assert _close(page.evaluate(ON_SLOT_JS, [BLOCK, 0]), before)
    # validated from there (Ctrl+Entrée), it is written to its own page
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.success").last).to_contain_text("Signature ajoutée")
    expect(page.locator(BLOCK)).to_have_count(0)
    target = tmp_path / "signe.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    doc = pymupdf.open(target)
    try:
        images = [len(p.get_images()) for p in doc]
    finally:
        doc.close()
    assert images == [1, 0, 0]


def test_a_signature_being_placed_is_moved_on_its_page_while_another_page_is_current(page, ui):
    ui.open_bytes(page, "signature.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "signature.pdf", 3)
    # the view shows the bottom of page 1 (the larger part) and the top of page 2
    page.evaluate("""() => {
      const viewer = document.getElementById('viewer');
      const slot = document.querySelector('.page-slot[data-page="1"]');
      viewer.scrollTop = slot.offsetTop - viewer.clientHeight * 0.65;
    }""")
    page.wait_for_timeout(400)
    assert page.evaluate("Editor.state.page") == 0
    _draw_signature(page, ui)
    # a press on page 2 makes it the current page, nothing moves on the screen
    slot = page.locator('.page-slot[data-page="1"]').bounding_box()
    page.mouse.click(slot["x"] + slot["width"] / 2, slot["y"] + 40)
    page.wait_for_function("Editor.state.page === 1")
    expect(page.locator(BLOCK)).to_have_count(1)
    before = page.evaluate(ON_SLOT_JS, [BLOCK, 0])
    assert before is not None
    scale = page.evaluate("document.querySelector('.page-slot[data-page=\"0\"]').getBoundingClientRect().height")
    image = page.get_by_alt_text("Signature à poser")
    box = image.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2 - 60, steps=4)
    page.mouse.up()
    after = page.evaluate(ON_SLOT_JS, [BLOCK, 0])
    assert after is not None
    assert abs(after[0] - before[0]) <= 0.004
    assert abs((before[1] - after[1]) * scale - 60) <= 2, (before, after)


def _open_boxes(page):
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "nature.pdf", "mimeType": "application/pdf", "buffer": fc.form_pdf()}])
    expect(page.locator("#doc-name")).to_have_text("nature.pdf")
    page.wait_for_function("document.getElementById('page-image').complete")


def _click_box(page, n, index):
    """Click a little beside the drawn box `index` of page `n` (0 based), wherever that page is."""
    _kind, (cx, cy), side = fc.BOXES[n][index]
    slot = page.locator(f'.page-slot[data-page="{n}"]').bounding_box()
    s = slot["width"] / fc.WIDTH
    page.mouse.click(slot["x"] + (cx + side / 2 + 3) * s, slot["y"] + (cy - 2) * s)


def _drawn(page, n):
    return page.evaluate(f"Editor.api('/api/cocher/drawings/{n}').then(r => r.drawings)")


def test_the_marks_of_cocher_survive_a_scroll_to_the_next_page_and_are_written_to_their_page(page, ui):
    _open_boxes(page)
    ui.command(page, "Cocher").click()
    expect(page.get_by_role("group", name="Outil Cocher")).to_be_visible()
    for index in (0, 1):
        _click_box(page, 0, index)
        expect(page.locator(MARK)).to_have_count(index + 1)
    before = page.evaluate(ON_SLOT_JS, [MARK, 0])
    assert before is not None
    _scroll_to_page(page, 1)
    # the marks are still there, on their own page
    expect(page.locator(MARK)).to_have_count(2)
    assert _close(page.evaluate(ON_SLOT_JS, [MARK, 0]), before)
    assert "Marques non écrites retirées" not in page.locator("#messages").inner_text()
    # a box of the page now current is not ticked over the marks waiting on the other page:
    # the click is refused with a message, nothing is dropped
    _click_box(page, 1, 0)
    expect(page.locator("#messages")).to_contain_text("page 1")
    expect(page.locator(MARK)).to_have_count(2)
    # written from there, they go to their own page
    page.get_by_role("group", name="Outil Cocher").get_by_role("button", name="Écrire les marques").click()
    expect(page.locator(".message.success").last).to_contain_text("2 marques écrites")
    expect(page.locator(MARK)).to_have_count(0)
    assert len([d for d in _drawn(page, 0) if d["type"] == "f"]) == 2
    assert [d for d in _drawn(page, 1) if d["type"] == "f"] == []
