"""Step 74, recette 74 points 1 to 5 in the real pywebview window (WebView2).

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (model: tests/e2e/test_e33_fenetre_reelle.py): the icon is
hovered and clicked by CDP, the clipboard is the one of Windows, and the file is written by the
application itself where the dialog would put it (the dialog of Windows alone is replaced).
"""

from __future__ import annotations

import os
import zipfile

import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
import test_e33_fenetre_reelle as E33
from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _tag(page):
    F33.wait_layer(page, 0)
    tag = page.locator('.page-slot[data-page="0"] > .tab-layer .tab-tag')
    expect(tag).to_have_text("Tableau, 3 pages", timeout=30000)
    return tag


def test_the_icon_copies_the_whole_table_to_windows(browser, tmp_path):
    with W._window(browser, tmp_path, E33._pdf(tmp_path, F.long_table(3), "stock.pdf")) as (_proc, page):
        tag = _tag(page)
        page.bring_to_front()
        tag.hover()
        expect(page.locator('.page-slot[data-page="0"] .tab-hl')).to_have_count(1)
        E33._empty_clipboard()
        tag.click()
        page.locator("#sel-menu").get_by_role("menuitem", name="Copier le tableau entier").click()
        got = E33._wait_clipboard("html")
        assert got["text"].rstrip("\n") == "\n".join("\t".join(r) for r in F.long_rows(3))
        assert got["html"].count("<tr") == 19
        page.mouse.move(5, 5)
        expect(page.locator(".tab-hl")).to_have_count(0)


def test_the_window_writes_the_excel_file_where_the_dialog_says(browser, tmp_path):
    target = tmp_path / "stock complet.xlsx"
    with W._window(browser, tmp_path, E33._pdf(tmp_path, F.long_table(3), "stock.pdf")) as (_proc, page):
        tag = _tag(page)
        page.evaluate("(path) => { Editor.pickSavePath = async () => path; }", str(target))
        tag.click()
        page.locator("#sel-menu").get_by_role("menuitem", name="Enregistrer pour Excel…").click()
        expect(page.get_by_text("Tableau enregistré").first).to_be_visible(timeout=20000)
    with zipfile.ZipFile(target) as pack:
        assert pack.read("xl/worksheets/sheet1.xml").count(b"<row") == 19
