"""B05, recipe point 11: « Ajouter du texte » (the « Texte » tool of step 03) uses the
shared bar; italic, underline, alignment and line height are written in the added text
and read back as in point 13.

From the page: Texte, a click on the page, two lines typed, Italique, Souligné, Centrer,
Interligne 1.5, Valider. Then the document read by the engine: each line in an italic
Helvetica at 12 pt, black; a stroke under each line as wide as it to 1 pt; the middle of
each line at the middle of the block to 1 pt; baselines 1.5 * 12 pt apart to 0.5 pt.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, richtext
from fixtures import e07_pdfs

LINES = ["Première ligne ajoutée, plus longue que l'autre", "Courte"]


def _at(page, x, y):
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    return {"x": x * s, "y": y * s}


def test_added_text_italic_underlined_centred_line_height_read_back(page, ui):
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.command(page, "Texte").click()
    page.locator("#page-image").click(position=_at(page, 100, 600))
    block = page.get_by_role("group", name="Bloc de texte")
    expect(block).to_be_visible()
    # step 09 (recette point 9): the bar of the block is in the panel, « Mise en forme »
    block = page.locator("#side").get_by_role("toolbar", name="Mise en forme du texte")
    page.get_by_label("Texte à ajouter").fill("\n".join(LINES))
    for name in ("Italique", "Souligné", "Centrer"):
        button = block.get_by_role("button", name=name, exact=True)
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
    block.get_by_label("Interligne").fill("1.5")
    block.get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout de texte"

    with document.locked() as doc:
        p = doc[0]
        spans = [s for blk in p.get_text("dict")["blocks"] for ln in blk.get("lines", [])
                 for s in ln["spans"] if any(t in s["text"] for t in LINES)]
        hits = [p.search_for(t)[0] for t in LINES]
        strokes = [d["rect"] for d in p.get_drawings() if d["rect"].y0 > 590]
    # italic, size, colour of every written span
    assert spans
    for s in spans:
        assert s["flags"] & 2 or "Oblique" in s["font"] or "Italic" in s["font"], s["font"]
        assert "Helvetica" in s["font"] or "Arial" in s["font"], s["font"]
        assert round(s["size"], 1) == 12.0 and s["color"] == 0
    # underline: one stroke under each line, as wide as it
    assert len(strokes) == len(LINES), strokes
    for hit in hits:
        under = [r for r in strokes if hit.y0 < r.y0 <= hit.y1 + 3]
        assert len(under) == 1, (hit, strokes)
        assert under[0].x0 == pytest.approx(hit.x0, abs=1) and under[0].x1 == pytest.approx(hit.x1, abs=1)
    # centred, line height 1.5
    b = next(b for b in richtext.analyze(0)["blocks"] if b["text"].startswith("Première"))
    assert [ln["text"] for ln in b["lines"]] == LINES
    mid = (b["rect"][0] + b["rect"][2]) / 2
    for ln in b["lines"]:
        assert (ln["rect"][0] + ln["rect"][2]) / 2 == pytest.approx(mid, abs=1), ln["text"]
    assert b["lines"][1]["baseline"] - b["lines"][0]["baseline"] == pytest.approx(18, abs=0.5)
    assert pymupdf.Rect(b["rect"]).x0 >= 100 - 0.5
