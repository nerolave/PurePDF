"""Defect (ergonomics pass, step 02, turn 1): thumbnails are squeezed into strips.

The thumbnail column is a flex column whose buttons shrink to fit its height: with a
document of more than a few pages, each thumbnail button becomes a strip of about
30 px while its image keeps about 170 px. Each thumbnail then shows only the top of
its page, the next one painted over the rest, and the page number is hidden; the
shape of a rotated page (point 1: "les vignettes ... montrent la rotation") and the
pages to select, delete or drag (points 2 and 3) cannot be seen.

Expected: the image of every thumbnail lies entirely inside its own thumbnail, the
rotated one included (any fix will do: no shrink, scaled images, a scrolled column).
"""

from __future__ import annotations

from fixtures import e02_pdfs as f

BOXES = """() => Array.from(document.querySelectorAll('.thumb')).slice(0, 4).map(t => {
  const b = t.getBoundingClientRect(), i = t.querySelector('img').getBoundingClientRect();
  return {page: Number(t.dataset.page) + 1, button: [Math.round(b.top), Math.round(b.bottom)],
          image: [Math.round(i.top), Math.round(i.bottom)],
          inside: i.top >= b.top - 1 && i.bottom <= b.bottom + 1 && i.height > 0};
})"""


def test_each_thumbnail_shows_its_whole_page(page):
    page.set_viewport_size({"width": 1024, "height": 700})
    f.open_doc(page, f.words_pdf([f"mot{i}" for i in range(12)]))
    f.thumb(page, 2).click()
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    page.wait_for_function("Editor.state.doc.pages[1].rotation === 90")
    # precondition: the images of the first thumbnails are loaded (their size is known)
    page.wait_for_function("""Array.from(document.querySelectorAll('.thumb img')).slice(0, 4)
                              .every(i => i.complete && i.naturalHeight > 0)""")
    boxes = page.evaluate(BOXES)
    assert len(boxes) == 4
    cut = [b for b in boxes if not b["inside"]]
    assert not cut, f"thumbnail image larger than its thumbnail (page cut, neighbour painted over): {cut}"
