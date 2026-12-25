"""Step 08, point 15 in the real pywebview window (WebView2), driven by CDP.

Skipped unless EDITOR_TEST_REAL_WINDOW=1. A stroke drawn with the mouse of CDP
(page.mouse, never dispatchEvent) in « Dessiner », validated and posed, adds the
image; a name typed in « Saisir son nom » in a font of the list, validated and
posed, adds the text. Both are read back in the PDF written apart by the extract
route of step 02 (no native dialog, the document unchanged by that read).
"""

from __future__ import annotations

import os
import time

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs
from fixtures.e08_fenetre import real_window

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

BLOCK = ".e03-image"


def _written(page, folder, name):
    count = page.evaluate("Editor.api('/api/document').then(d => d.page_count)")
    target = folder / name
    page.evaluate("""([pages, path]) => Editor.api('/api/pages/extract',
                       {json: {pages, path, overwrite: true}, quiet: true})""",
                  [list(range(count)), str(target)])
    return pymupdf.open(target)


def _menu_item(page, name, *, ui):
    """Step 09: the way `name` is a tab of the window « Signature » (formerly an item of a menu)."""
    return ui.signature_tab(page, name)


def test_drawn_and_typed_signatures_in_the_real_window(browser, tmp_path, ui):
    pdf = tmp_path / "signer.pdf"
    pdf.write_bytes(e03_pdfs.pages_pdf())
    with real_window(pdf, tmp_path, browser.browser_type, ready_pages=3) as page:
        assert page.evaluate("!!(window.pywebview && window.pywebview.api)")
        # Dessiner, by the mouse of CDP
        dialog = _menu_item(page, "Dessiner", ui=ui)
        expect(dialog).to_be_visible()
        dialog.get_by_label("Couleur", exact=True).fill("#c81e1e")
        box = dialog.get_by_label("Cadre de dessin").bounding_box()
        y = box["y"] + box["height"] / 2
        page.mouse.move(box["x"] + 40, y)
        page.mouse.down()
        for i in range(1, 21):
            page.mouse.move(box["x"] + 40 + i * (box["width"] - 80) / 20, y + (15 if i % 2 else -15))
            time.sleep(0.02)
        page.mouse.up()
        dialog.get_by_role("button", name="Poser la signature seule").click()
        expect(page.get_by_alt_text("Signature à poser")).to_be_visible()
        page.locator(BLOCK).get_by_role("button", name="Valider").click()
        expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
        doc = _written(page, tmp_path, "dessin.pdf")
        images = doc[0].get_images(full=True)
        assert images and images[0][1] != 0  # image with its /SMask

        # Saisir son nom, typed by the keyboard of CDP
        fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
        if not fonts:
            pytest.skip("no handwriting font installed")
        dialog = _menu_item(page, "Saisir son nom", ui=ui)
        expect(dialog.get_by_label("Police").locator("option")).to_have_count(len(fonts))
        dialog.get_by_label("Police").select_option(fonts[0]["id"])
        dialog.get_by_label("Nom", exact=True).click()
        page.keyboard.type("Claire Fenetre")
        dialog.get_by_role("button", name="Poser la signature seule").click()
        expect(page.get_by_label("Nom à poser")).to_have_text("Claire Fenetre")
        page.locator(BLOCK).get_by_role("button", name="Valider").click()
        expect(page.locator(BLOCK)).to_have_count(0)
        messages = page.locator(".message").all_text_contents()
        assert page.evaluate("Editor.state.doc.undo_label") == "Ajout d'une signature tapée", messages
        doc = _written(page, tmp_path, "nom.pdf")
        assert "Claire Fenetre" in doc[0].get_text().replace("\xa0", " ")
        family = fonts[0]["family"].replace(" ", "").lower()
        spans = [s for b in doc[0].get_text("dict")["blocks"] for line in b.get("lines", [])
                 for s in line["spans"] if "Claire" in s["text"]]
        assert spans and spans[0]["font"].split("+")[-1].replace(" ", "").lower().startswith(family)
