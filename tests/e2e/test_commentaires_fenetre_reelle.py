"""The comments beside the page and « Remplir » in the real pywebview window: a block moved by the mouse,
the presentation full screen (F5), a field filled (E), « Non » to the comments of the presentation, the
file saved and read again; the same in a second tab, which is an iframe of another engine.

Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
from test_e34_onglets import _open
from test_e67_fenetre_reelle import _close, _main, _rect
from test_e81_fenetre_reelle import OFF, ON
from test_fix_plein_ecran_f11 import _screen_of, _until
from fixtures.e08_formulaires_pdfs import kinds_pdf

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

READY = "() => !!(window.Editor && Editor.presentation && Editor.state.doc && Editor.annoter)"
FILLING = "() => document.getElementById('stage').classList.contains('e89-fill-on')"
COMMENT = """async ([text, x, y]) => {
  await Editor.api('/api/annoter/comment', {json: {text, revision: Editor.state.doc.revision,
    point: {page: 0, x, y}}});
  await Editor.refresh(); }"""
LIST = "async () => (await Editor.api('/api/annoter/list')).items.map((it) => it.text)"
FIELD = """async () => (await Editor.api('/api/overlay/fields')).fields.find((f) => f.name === 'nom').value"""


def _parcours(top, view, hwnd, path):
    """``top`` holds the mouse and the keyboard, ``view`` the page of the document (itself or a tab)."""
    view.wait_for_function(READY)
    view.evaluate(COMMENT, ["Déjà là", 380, 200])
    view.get_by_role("button", name="Afficher les commentaires", exact=True).click()
    card = view.locator(".marge-card", has_text="Déjà là")
    expect(card).to_be_visible()
    top.wait_for_timeout(500)
    before = card.bounding_box()
    x, y = before["x"] + 40, before["y"] + 14
    top.mouse.move(x, y)
    top.mouse.down()
    top.mouse.move(x, y + 60, steps=5)
    top.mouse.move(x, y + 120, steps=5)
    top.mouse.up()
    assert _until(lambda: abs(card.bounding_box()["y"] - before["y"] - 120) < 12), \
        f"the block went from {before['y']} to {card.bounding_box()['y']}"

    shape, screen = _rect(hwnd), _screen_of(hwnd)
    view.locator("#viewer").click(position={"x": 5, "y": 5})
    top.keyboard.press("F5")
    view.wait_for_function(ON)
    assert _until(lambda: _rect(hwnd) == screen), "F5 left the window out of the full screen"
    bar = view.get_by_role("group", name="Barre de la présentation")
    bar.get_by_role("button", name="Modifier", exact=True).click()
    bar.get_by_role("button", name="Commenter", exact=True).click()
    page_box, screen_box = (view.locator(s).first.bounding_box() for s in ("#page-column .page-slot", "#viewer"))
    # on the page and on the screen: at the width of the window the page is taller than it
    top.mouse.click(page_box["x"] + page_box["width"] * 0.8, screen_box["y"] + screen_box["height"] * 0.6)
    view.get_by_label("Texte du commentaire").fill("Le temps de la présentation")
    top.keyboard.press("Control+Enter")
    assert _until(lambda: len(view.evaluate(LIST)) == 2), view.evaluate(LIST)
    top.keyboard.press("e")
    view.wait_for_function(FILLING)
    view.locator('#form-layer .e08f-field[aria-label^="nom"]').first.click()
    top.keyboard.type("Camille")
    top.keyboard.press("Escape")
    assert _until(lambda: view.evaluate(FIELD) == "Camille"), view.evaluate(FIELD)
    ask = view.locator("#e89-garder")
    for _ in range(3):
        if ask.is_visible():
            break
        top.keyboard.press("Escape")
        top.wait_for_timeout(500)
    ask.get_by_role("button", name="Non").click()
    view.wait_for_function(OFF)
    assert _until(lambda: _rect(hwnd) == shape), "the window did not take its shape back"
    assert _until(lambda: view.evaluate(LIST) == ["Déjà là"]), view.evaluate(LIST)
    assert view.evaluate(FIELD) == "Camille", "« Non » took back what was filled"

    top.keyboard.press("Control+s")
    assert _until(lambda: not view.evaluate("Editor.state.doc.modified"), 15), "Ctrl+S did not save"
    with pymupdf.open(path) as doc:
        page = doc[0]
        assert {w.field_name: w.field_value for w in page.widgets()}["nom"] == "Camille"
        assert [a.info["content"] for a in page.annots() if a.info["content"]] == ["Déjà là"]


def _pdf(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(kinds_pdf())
    return path


def test_a_block_moved_then_a_field_filled_in_the_presentation(browser, tmp_path, _preferences_file):
    path = _pdf(tmp_path, "un.pdf")
    with W._window(browser, tmp_path, path) as (proc, page):
        _parcours(page, page, _main(proc.pid), path)
        _close(proc)


def test_the_same_in_a_second_tab(browser, tmp_path, _preferences_file):
    first, second = _pdf(tmp_path, "un.pdf"), _pdf(tmp_path, "deux.pdf")
    with W._window(browser, tmp_path, first) as (proc, page):
        page.wait_for_function("() => !!(window.Editor && Editor.tabs && Editor.tabs.openPath)", timeout=20000)
        tabs, frame = _open(page, second, 2)
        assert tabs[-1]["kind"] == "frame", "precondition: deux.pdf did not open in a tab of its own"
        _parcours(page, frame, _main(proc.pid), second)
        _close(proc)
