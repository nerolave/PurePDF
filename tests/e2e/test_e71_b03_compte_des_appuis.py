"""Step 71, B03, the category: a mouse event made by the bridge of the finger says what the browser
would have said. The taps are counted as clicks are: ``detail`` of mousedown, mouseup and click
grows on a tap near the previous one and soon after it, a dblclick follows the second click only,
and a tap far away, a slide or a pause starts the count again at 1. A triple tap on a word keeps the
word selected (selection.js selects the word from the second press on).
"""

from __future__ import annotations

import pymupdf

from fixtures import e33_pdfs as F
from test_e71_glisser_au_doigt import centre, finger_page, open_doc, slide, tap  # noqa: F401

RECORD = """() => {
  window.__seen = [];
  for (const t of ["mousedown", "mouseup", "click", "dblclick"]) {
    document.getElementById("viewer").addEventListener(t, (e) => window.__seen.push(t + ":" + e.detail));
  }
}"""


def _pdf() -> bytes:
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 100), f"Feuille{i + 1} un deux trois", fontsize=20)
    return doc.tobytes()


def _seen(page) -> list[str]:
    out = page.evaluate("window.__seen")
    page.evaluate("window.__seen = []")
    return out


def _word(page, ui):
    open_doc(page, ui, _pdf(), "mots.pdf", 3)
    F.wait_layer(page, 0)
    word = F.words(page).nth(1)
    return word, centre(word.bounding_box())


def test_taps_are_counted_as_the_browser_counts_clicks(finger_page, ui):
    page = finger_page
    word, c = _word(page, ui)
    page.evaluate(RECORD)

    for _ in range(3):
        tap(page, *c)
        page.wait_for_timeout(80)
    page.wait_for_timeout(300)
    assert _seen(page) == [
        "mousedown:1", "mouseup:1", "click:1",
        "mousedown:2", "mouseup:2", "click:2", "dblclick:2",
        "mousedown:3", "mouseup:3", "click:3",
    ]
    assert page.evaluate("String(getSelection())").strip() == "un"  # a triple tap keeps the word

    page.wait_for_timeout(700)  # past the double click time: a new count
    tap(page, *c)
    page.wait_for_timeout(300)
    assert [s for s in _seen(page) if s.startswith("mousedown")] == ["mousedown:1"]


def test_a_far_tap_or_a_slide_starts_the_count_again(finger_page, ui):
    page = finger_page
    word, c = _word(page, ui)
    far = centre(F.words(page).nth(3).bounding_box())
    assert abs(far[0] - c[0]) > 40
    page.evaluate(RECORD)

    tap(page, *c)
    page.wait_for_timeout(80)
    tap(page, *far)
    page.wait_for_timeout(300)
    downs = [s for s in _seen(page) if s.startswith(("mousedown", "dblclick"))]
    assert downs == ["mousedown:1", "mousedown:1"], downs

    page.wait_for_timeout(700)
    slide(page, c, (c[0] + 60, c[1]), steps=5)
    tap(page, *c)
    page.wait_for_timeout(300)
    downs = [s for s in _seen(page) if s.startswith(("mousedown", "dblclick"))]
    assert downs == ["mousedown:1", "mousedown:1"], downs
