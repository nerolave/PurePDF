"""Step 49, recette point 3, defect B01.

Defect: an operation that changes the document starts the search again from the page of the
current occurrence. Until a slice of the search reaches that page, the occurrences found before
it are counted but none is current, and the counter says « 0 sur 1… ».

Expected (point 3): the counter says « 3 sur 17 », or « Aucun résultat »; never « 0 sur N ».

The window is made long by the test alone: every page the engine reads costs 20 ms more (the
reader of a page of app.engine.recherche wrapped, the code of the application unchanged), so the
slices from page 8 to page 151 take some seconds.
"""

from __future__ import annotations

import re
import time

from playwright.sync_api import expect

from app.engine import recherche
from fixtures import e49_pdfs as F

COUNT = "#find-count"

_WATCH = """() => {
  window.__counts = [];
  const c = document.getElementById('find-count');
  new MutationObserver(() => window.__counts.push(
    {text: c.textContent, hits: document.querySelectorAll('.find-hit').length}))
    .observe(c, {childList: true, characterData: true, subtree: true});
}"""


def test_the_counter_never_says_0_sur_n_while_a_change_searches_again(page, ui, monkeypatch):
    ui.open_bytes(page, "long.pdf", F.long_doc())
    ui.wait_open(page, "long.pdf", 300)
    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("aiguille")
    expect(page.locator(COUNT)).to_have_text("1 sur 3", timeout=20000)
    page.keyboard.press("Enter")   # the passage chosen in the panel (step 86)
    page.keyboard.press("Enter")
    expect(page.locator(COUNT)).to_have_text("2 sur 3")   # page 151
    page.wait_for_function("Editor.state.page === 150")

    read = recherche._page_text

    def slow(doc, n):
        time.sleep(0.02)
        return read(doc, n)

    monkeypatch.setattr(recherche, "_page_text", slow)
    page.evaluate(_WATCH)
    revision = page.evaluate("Editor.state.doc.revision")
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function(f"Editor.state.doc.revision !== {revision}")
    expect(page.locator(COUNT)).to_have_text("2 sur 3", timeout=30000)
    counts = page.evaluate("window.__counts")

    # precondition: the window was there, an occurrence shown before page 151 was reached
    assert any(c["hits"] and c["text"] != "2 sur 3" for c in counts), counts
    wrong = [c["text"] for c in counts if re.match(r"^0 sur \d", c["text"])]
    assert not wrong, f"the counter said {wrong}; all: {counts}"
