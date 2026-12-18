"""Step 08, point 8 in the real pywebview window (WebView2), driven by CDP.

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop.
A right click of the mouse of CDP (page.mouse, never dispatchEvent) on a thumbnail opens the
editor's menu, not the native one of WebView2 (the contextmenu event reaches the document
already cancelled); "Tourner à droite" and "Supprimer" act, read back in the PDF; the Delete
key of CDP deletes the selected page.

Substitution, declared: "Sauvegarder dans un nouveau PDF" and "Insérer un PDF après cette
page" are proved up to the choice of the path. A native dialog would block Playwright, so the
test replaces, on the page side only, the two functions of the pywebview bridge that open
them (window.pywebview.api.pick_save_path and pick_files) by stand-ins that record their call
and give a path. Everything after (Editor.pickSavePath and pickFile in their native branch,
the routes, the engine) is the real chain. The Python side of the dialogs is not exercised.
"""

from __future__ import annotations

import os

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_pdfs as f
from fixtures.e08_fenetre import real_window

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _pdf(tmp_path, count=5):
    path = tmp_path / "lettres.pdf"
    path.write_bytes(f.named_pages_pdf(count))
    return path


def _wait_thumbs(page):
    page.wait_for_function("""Array.from(document.querySelectorAll('.thumb img'))
                              .every(i => i.complete && i.naturalHeight > 0)""")


def _thumb_centre(page, n):
    box = page.get_by_role("button", name=f"Page {n}", exact=True).locator("img").bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def _menu(page):
    return page.get_by_role("menu", name="Pages")


def _right_click(page, n):
    page.mouse.click(*_thumb_centre(page, n), button="right")
    expect(_menu(page)).to_be_visible()


def _click_entry(page, label):
    box = _menu(page).get_by_role("menuitem", name=label, exact=True).bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(_menu(page)).to_be_hidden()


def _rotations(page, folder):
    count = page.evaluate("Editor.api('/api/document').then(d => d.page_count)")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"rot_{len(list(folder.glob('rot_*.pdf')))}.pdf"
    page.evaluate("""([pages, path]) => Editor.api('/api/pages/extract',
                       {json: {pages, path, overwrite: true}, quiet: true})""",
                  [list(range(count)), str(target)])
    doc = pymupdf.open(target)
    try:
        return [p.rotation for p in doc]
    finally:
        doc.close()


def test_right_click_menu_rotates_and_deletes_and_the_delete_key_in_the_real_window(browser, tmp_path):
    with real_window(_pdf(tmp_path), tmp_path, browser.browser_type, ready_pages=5) as page:
        _wait_thumbs(page)
        assert page.evaluate("!!(window.pywebview && window.pywebview.api)")
        # probe only: records whether the contextmenu event reached the document cancelled
        page.evaluate("""window.__menus = [];
            document.addEventListener('contextmenu', (e) => window.__menus.push(e.defaultPrevented))""")
        _right_click(page, 2)
        assert page.evaluate("window.__menus") == [True], "the native menu of WebView2 was not cancelled"
        # the names of the entries, without the key shown at the right of Supprimer (step 09, <kbd>)
        assert _menu(page).get_by_role("menuitem").evaluate_all("els => els.map((e) => { const c = e.cloneNode(true); c.querySelectorAll('kbd').forEach((k) => k.remove()); return c.textContent.trim(); })") == [
            "Tourner à gauche", "Tourner à droite", "Supprimer", "Enregistrer dans un nouveau PDF",
            "Insérer un PDF après cette page"]
        _click_entry(page, "Tourner à droite")
        page.wait_for_function("Editor.state.doc.can_undo", timeout=10000)
        assert _rotations(page, tmp_path / "r") == [0, 90, 0, 0, 0]
        _right_click(page, 3)
        _click_entry(page, "Supprimer")
        page.wait_for_function("Editor.state.doc.page_count === 4", timeout=10000)
        assert f.order_by_api(page, tmp_path / "o") == ["A", "B", "D", "E"]
        page.mouse.click(*_thumb_centre(page, 1))
        page.wait_for_function("Editor.state.selection.length === 1 && Editor.state.selection[0] === 0")
        page.keyboard.press("Delete")
        page.wait_for_function("Editor.state.doc.page_count === 3", timeout=10000)
        assert f.order_by_api(page, tmp_path / "o") == ["B", "D", "E"]


def test_save_to_a_new_pdf_and_insert_up_to_the_path_in_the_real_window(browser, tmp_path):
    out = tmp_path / "nouveau.pdf"
    source = tmp_path / "source.pdf"
    source.write_bytes(f2.source_pdf())
    with real_window(_pdf(tmp_path), tmp_path, browser.browser_type, ready_pages=5) as page:
        _wait_thumbs(page)
        # the substitution of the docstring: the bridge functions that open the native dialogs
        page.evaluate("""([out, src]) => { window.__asked = [];
            window.pywebview.api.pick_save_path = async (s) => { window.__asked.push(['save', s]); return out; };
            window.pywebview.api.pick_files = async (a, m) => { window.__asked.push(['open', a, m]); return src; }; }""",
                      [str(out), str(source)])
        page.mouse.click(*_thumb_centre(page, 2))
        page.keyboard.down("Control")
        page.mouse.click(*_thumb_centre(page, 4))
        page.keyboard.up("Control")
        assert page.evaluate("Editor.state.selection") == [1, 3]
        _right_click(page, 4)
        _click_entry(page, "Enregistrer dans un nouveau PDF")
        expect(page.locator(".message.success").filter(
            has_text="2 pages enregistrées dans").last).to_be_visible()
        assert f.names_of(out) == ["B", "D"]
        assert page.evaluate("window.__asked")[0][0] == "save"
        assert not f2.doc_state(page)["modified"]
        _right_click(page, 4)
        _click_entry(page, "Insérer un PDF après cette page")
        expect(page.locator(".message.success").filter(
            has_text="2 pages insérées après la page 4").last).to_be_visible()
        # several PDFs may be chosen at once since version 1.26
        assert page.evaluate("window.__asked")[1] == ["open", ".pdf,application/pdf", True]
        assert f.order_by_api(page, tmp_path / "o") == ["A", "B", "C", "D", "?", "?", "E"]
