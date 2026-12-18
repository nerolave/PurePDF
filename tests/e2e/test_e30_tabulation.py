"""Step 30 from the page: the order of tabulation (recette 30, points 16 and 17).

« Ordre de tabulation » of « Préparer » numbers the fields on the page and lists them with
Monter and Descendre (by the keyboard, the focus follows the field moved) and « Trier par
position ». Then « Remplir »: the key Tab goes from field to field in that order, at once
(without opening the file again) and after Enregistrer sous and a new opening. Read on the page
(badges, list, the control focused), by GET /api/formprep/fields and by PyMuPDF (the order of
/Annots of the saved file). A page turned by 90 degrees sorts by the rows of the screen.
"""

from __future__ import annotations

import os
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e30_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
PROPS = "#panel-form .e29-props"
TABS = '#panel-form ol[aria-label="Champs de la page dans l\'ordre de tabulation"]'


def _until(page, expr, arg=None, timeout=10.0):
    """Poll `expr` until true. It may return a promise (Editor.api): page.wait_for_function takes
    a pending promise for a truthy value and returns at once, page.evaluate awaits it."""
    for _ in range(int(timeout * 10)):
        if page.evaluate(expr, arg):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"still false after {timeout} s: {expr}")


def _pdf(rects, rotation=0) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for name, rect in rects.items():
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(rect)
        page.add_widget(w)
    if rotation:
        page.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data


# /Annots order a, b, c; on screen b is left of a on the same row, c below
FIELDS = {"a": [300, 100, 400, 122], "b": [100, 104, 200, 126], "c": [100, 200, 200, 222]}


def _captures(tmp_path) -> Path:
    folder = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _mode(page, name):
    return page.locator(MODE).get_by_role("button", name=name, exact=True)


def _open(page, ui, data, name="ordre.pdf"):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    ui.open_task(page, "Formulaire")


def _tab_button(page):
    return page.locator("#panel-form").get_by_role("button", name="Ordre de tabulation", exact=True)


def _rows(page):
    return [t.strip() for t in page.locator(f"{TABS} .e30-tabname").all_inner_texts()]


def _expect_order(page, names):
    expect(page.locator(f"{TABS} .e30-tabname")).to_have_text([f"{i + 1}. {n}" for i, n in enumerate(names)])
    for i, n in enumerate(names):
        expect(page.locator(f'.e29-field[data-name="{n}"] .e30-tab')).to_have_text(str(i + 1))
    _until(page, "(names) => Editor.api('/api/formprep/fields').then(d => d.fields.slice()"
                 ".sort((x, y) => x.tab - y.tab).map(f => f.name).join() === names.join())", arg=names)


def _tab_through(page, names):
    """Focus the control of the first field on the page, then Tab: the controls focused in turn."""
    layer = page.locator("#form-layer")
    layer.locator(f'.e08f-field[aria-label="{names[0]}"]').focus()
    seen = [page.evaluate("document.activeElement.getAttribute('aria-label')")]
    for _ in names[1:]:
        page.keyboard.press("Tab")
        seen.append(page.evaluate("document.activeElement.getAttribute('aria-label')"))
    return seen


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    for _ in range(100):
        if path.exists():
            return
        page.wait_for_timeout(100)
    raise RuntimeError(f"precondition: the file {path} is saved")


def test_the_order_is_numbered_on_the_page_and_changed_by_the_keyboard(page, ui, tmp_path):
    _open(page, ui, _pdf(FIELDS))
    _mode(page, "Préparer").click()
    button = _tab_button(page)
    expect(button).to_have_attribute("aria-pressed", "false")
    expect(page.locator(".e30-tab")).to_have_count(0)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    _expect_order(page, ["a", "b", "c"])
    expect(page.locator(TABS).get_by_role("button", name="Monter\u00a0: a")).to_be_disabled()
    expect(page.locator(TABS).get_by_role("button", name="Descendre\u00a0: c")).to_be_disabled()
    # Descendre by the keyboard: the focus follows a to its new row
    page.locator(TABS).get_by_role("button", name="Descendre\u00a0: a").focus()
    page.keyboard.press("Enter")
    _expect_order(page, ["b", "a", "c"])
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Descendre\u00a0: a"
    page.keyboard.press("Enter")
    _expect_order(page, ["b", "c", "a"])
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Monter\u00a0: a"
    page.keyboard.press("Enter")
    _expect_order(page, ["b", "a", "c"])
    folder = _captures(tmp_path)
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        page.locator("#side").screenshot(path=str(folder / f"e30-ordre-panneau-{theme}.png"))
        page.locator("#viewer").screenshot(path=str(folder / f"e30-ordre-page-{theme}.png"))
    # each move is one step of « Annuler »
    page.locator("#btn-undo").click()
    _expect_order(page, ["b", "c", "a"])
    # sorted by position: the rows of the screen top to bottom, each from left to right
    page.locator(PROPS).get_by_role("button", name="Trier par position").click()
    _expect_order(page, ["b", "a", "c"])
    # out of the mode, no badge
    button.click()
    expect(page.locator(".e30-tab")).to_have_count(0)
    expect(page.locator(TABS)).to_have_count(0)


def test_tab_in_remplir_follows_the_order_at_once_and_after_saving_and_opening_again(page, ui, tmp_path):
    _open(page, ui, _pdf(FIELDS))
    assert _tab_through(page, ["a", "b", "c"]) == ["a", "b", "c"]
    _mode(page, "Préparer").click()
    _tab_button(page).click()
    page.locator(TABS).get_by_role("button", name="Monter\u00a0: c").click()
    page.locator(TABS).get_by_role("button", name="Monter\u00a0: c").click()
    _expect_order(page, ["c", "a", "b"])
    _mode(page, "Remplir").click()
    # at once: the page and the list of the panel
    expect(page.locator("#form-layer .e08f-field")).to_have_count(3)
    assert _tab_through(page, ["c", "a", "b"]) == ["c", "a", "b"]
    expect(page.locator("#panel-form .e03-form .e03-field .lb")).to_have_text(["c", "a", "b"])
    # saved: /Annots holds the order, no /Tabs left to override it
    target = tmp_path / "ordre.pdf"
    _save_as(page, target)
    doc = pymupdf.open(target)
    assert [w.field_name for w in doc[0].widgets()] == ["c", "a", "b"]
    assert doc.xref_get_key(doc[0].xref, "Tabs")[0] == "null"
    doc.close()
    # opened again
    _open(page, ui, target.read_bytes(), name="ordre-relu.pdf")
    expect(page.locator("#form-layer .e08f-field")).to_have_count(3)
    assert _tab_through(page, ["c", "a", "b"]) == ["c", "a", "b"]
    expect(page.locator("#panel-form .e03-form .e03-field .lb")).to_have_text(["c", "a", "b"])


@pytest.mark.parametrize("tabs, first", [("R", ["haut_gauche", "haut_droite", "bas_gauche"]),
                                         ("C", ["haut_gauche", "bas_gauche", "haut_droite"])])
def test_an_order_chosen_on_a_page_of_tabs_takes_tabs_away(page, ui, tmp_path, tabs, first):
    # B02: the page carries /Tabs /R or /C, whose order differs from /Annots and from the order chosen
    _open(page, ui, e30_pdfs.tabs_form(tabs), name=f"tabs-{tabs}.pdf")
    expect(page.locator("#form-layer .e08f-field")).to_have_count(3)
    if _tab_through(page, first) != first:
        raise RuntimeError(f"precondition: Tab follows /Tabs /{tabs} before any change")
    _mode(page, "Préparer").click()
    _tab_button(page).click()
    _expect_order(page, first)
    while _rows(page)[0] != "1. bas_gauche":
        page.locator(TABS).get_by_role("button", name="Monter\u00a0: bas_gauche").click()
        page.wait_for_timeout(200)
    page.locator(TABS).get_by_role("button", name="Descendre\u00a0: haut_gauche").click()
    wanted = ["bas_gauche", "haut_droite", "haut_gauche"]
    _expect_order(page, wanted)
    _mode(page, "Remplir").click()
    expect(page.locator("#form-layer .e08f-field")).to_have_count(3)
    assert _tab_through(page, wanted) == wanted
    target = tmp_path / f"tabs-{tabs}.pdf"
    _save_as(page, target)
    doc = pymupdf.open(target)
    assert doc.xref_get_key(doc[0].xref, "Tabs")[0] == "null"
    assert [w.field_name for w in doc[0].widgets()] == wanted
    doc.close()
    _open(page, ui, target.read_bytes(), name=f"tabs-{tabs}-relu.pdf")
    expect(page.locator("#form-layer .e08f-field")).to_have_count(3)
    assert _tab_through(page, wanted) == wanted
    expect(page.locator("#panel-form .e03-form .e03-field .lb")).to_have_text(wanted)


def test_on_a_turned_page_the_sort_follows_the_rows_of_the_screen(page, ui):
    # turned by 90 degrees, the screen shows (842 - y, x): r and p share the top row, r on the left,
    # q below; sorted by the unrotated rectangles it would be p, r, q
    rects = {"p": [100, 100, 200, 122], "q": [300, 500, 400, 522], "r": [100, 500, 200, 522]}
    _open(page, ui, _pdf(rects, rotation=90))
    _mode(page, "Préparer").click()
    _tab_button(page).click()
    _expect_order(page, ["p", "q", "r"])
    page.locator(PROPS).get_by_role("button", name="Trier par position").click()
    _expect_order(page, ["r", "p", "q"])
    boxes = {n: page.locator(f'.e29-field[data-name="{n}"]').bounding_box() for n in rects}
    assert abs(boxes["r"]["y"] - boxes["p"]["y"]) < 2 and boxes["r"]["x"] < boxes["p"]["x"]
    assert boxes["q"]["y"] > boxes["r"]["y"] + boxes["r"]["height"]
    _mode(page, "Remplir").click()
    expect(page.locator("#form-layer .e08f-field")).to_have_count(3)
    assert _tab_through(page, ["r", "p", "q"]) == ["r", "p", "q"]
