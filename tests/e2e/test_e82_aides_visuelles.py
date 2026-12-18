"""Step 82, recette points 1 to 4 in Chromium: show or hide the visual aids of the page.

1. The button « Aides visuelles » of the zoom bar hides at once, and shows again, the three aids: the
   icons of the tables to copy (step 74), the frames and badges « fx » of the fields of a calculation
   (step 69) and the tint of the fields of a form (blue background and border).
2. The option « Aides visuelles sur la page » of « Options » turns them off for good; the button is then
   not shown (choice of the lead).
3. Both choices are kept from one launch to the next (options.json, read again after a reload).
4. Hiding them sends nothing but the setting, changes neither a value typed in a field, nor the saved
   PDF, nor the pages printed (the print view is made of the images of the server).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from urllib.parse import urlparse

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f02
from fixtures import e33_pdfs as F33
from fixtures import e68_pdfs as f
from fixtures import e74_pdfs as F74
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

TINT = "rgb(220, 233, 252)"
WHITE = "rgb(255, 255, 255)"
LOOK = """() => Object.fromEntries([...document.querySelectorAll('#form-layer .e08f-field')].map((c) => {
  const box = c.closest('.e08f-box') || c;
  const s = getComputedStyle(box);
  return [c.e08Field.name, {outline: s.outlineStyle, back: s.backgroundColor, border: s.borderTopColor}];
}))"""


def _stored(key, expected, timeout=10.0):
    path = Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent / "options.json"
    deadline = time.monotonic() + timeout
    while True:
        try:
            got = json.loads(path.read_text(encoding="utf-8")).get("reglages", {}).get(key)
        except (OSError, ValueError):
            got = None
        if got == expected:
            return
        assert time.monotonic() < deadline, f"options.json holds {key}={got}, {expected} expected"
        time.sleep(0.05)


def _open_form(page, ui, name="aides.pdf"):
    ui.open_bytes(page, name, f.human_scripts_pdf())
    ui.wait_open(page, name, 1)
    page.wait_for_function("() => document.querySelectorAll('#form-layer .e08f-field').length >= 10")
    page.wait_for_function("() => document.querySelectorAll('#form-layer .e69-result').length === 3")


def _button(page):
    return page.locator("#zoom-pill").get_by_role("button", name="Aides visuelles", exact=True)


def _shown(page):
    return page.evaluate("document.documentElement.dataset.aides") == "on"


def _wait_aids(page, on: bool):
    page.wait_for_function("(v) => document.documentElement.dataset.aides === v", arg="on" if on else "off")


def _options_box(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    return page.locator("#panel-slot").get_by_role("checkbox", name="Aides visuelles sur la page", exact=True)


def _assert_form_aids(page, on: bool):
    got = page.evaluate(LOOK)
    text_fields = {n: v for n, v in got.items()}
    if on:
        assert {v["back"] for n, v in text_fields.items() if n in f.INPUTS} == {TINT}, got
        assert all(got[n]["outline"] != "none" for n in f.OUTPUTS), got
        expect(page.locator("#form-layer .e69-fx").first).to_be_visible()
    else:
        assert all(v["back"] in (WHITE, "rgba(0, 0, 0, 0)") for v in got.values()), got
        assert all(v["outline"] == "none" for v in got.values()), got
        assert all(v["border"] == "rgba(0, 0, 0, 0)" for v in got.values()), got
        expect(page.locator("#form-layer .e69-fx")).to_have_count(3)   # still there, only unseen
        for i in range(3):
            expect(page.locator("#form-layer .e69-fx").nth(i)).to_be_hidden()


def test_the_button_hides_and_shows_the_tint_and_the_frames_of_a_form(page, ui):
    _open_form(page, ui)
    button = _button(page)
    expect(button).to_be_visible()
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(button).to_have_attribute("title", "Masquer les aides visuelles (tableaux, champs de calcul, teinte des champs)")
    _assert_form_aids(page, True)
    button.click()
    _wait_aids(page, False)
    expect(button).to_have_attribute("aria-pressed", "false")
    expect(button).to_have_attribute("title", "Afficher les aides visuelles (tableaux, champs de calcul, teinte des champs)")
    _assert_form_aids(page, False)
    button.click()
    _wait_aids(page, True)
    _assert_form_aids(page, True)


def test_the_button_hides_and_shows_the_icons_of_the_tables(page, server):
    F33.open_pdf(page, server, F74.long_table(2), "stock.pdf", 2)
    tag = page.locator('.page-slot[data-page="0"] > .tab-layer .tab-tag')
    expect(tag).to_have_text("Tableau, 2 pages", timeout=20000)
    expect(tag).to_be_visible()
    _button(page).click()
    _wait_aids(page, False)
    expect(tag).to_be_hidden()
    _button(page).click()
    _wait_aids(page, True)
    expect(tag).to_be_visible()


def test_the_choice_of_the_button_is_kept_at_the_next_launch(page, ui):
    _open_form(page, ui)
    _button(page).click()
    _wait_aids(page, False)
    _stored("aides_affichees", False)
    page.reload()
    page.evaluate("Editor.ready")
    page.wait_for_function("Editor.reglage('aides_affichees') === false")
    _open_form(page, ui)
    _wait_aids(page, False)
    expect(_button(page)).to_have_attribute("aria-pressed", "false")
    _assert_form_aids(page, False)
    _button(page).click()
    _wait_aids(page, True)
    _stored("aides_affichees", True)


def test_the_option_turns_the_aids_off_removes_the_button_and_is_kept(page, ui):
    _open_form(page, ui)
    box = _options_box(page)
    expect(box).to_be_checked()
    box.uncheck()
    _wait_aids(page, False)
    expect(page.locator("#btn-aides")).to_be_hidden()
    _assert_form_aids(page, False)
    _stored("aides_visuelles", False)
    page.reload()
    page.evaluate("Editor.ready")
    page.wait_for_function("Editor.reglage('aides_visuelles') === false")
    _open_form(page, ui)
    _wait_aids(page, False)
    expect(page.locator("#btn-aides")).to_be_hidden()
    box = _options_box(page)
    expect(box).not_to_be_checked()
    box.check()
    _wait_aids(page, True)
    expect(page.locator("#btn-aides")).to_be_visible()
    _stored("aides_visuelles", True)
    _assert_form_aids(page, True)


def test_the_option_wins_over_the_button_even_when_it_was_shown(page, ui):
    """The button left on « shown » does not bring the aids back while the option is off."""
    _open_form(page, ui)
    _options_box(page).uncheck()
    _wait_aids(page, False)
    page.evaluate("document.getElementById('btn-aides').click()")   # a hidden button does nothing
    page.wait_for_timeout(200)
    assert not _shown(page)
    assert page.evaluate("Editor.reglage('aides_affichees')") is True


PRINT_COUNTER = """() => {
  window.__prints = [];
  window.print = () => {
    const v = document.getElementById('print-view');
    window.__prints.push(v ? {imgs: [...v.querySelectorAll('img')].map((i) => i.getAttribute('src')),
                              others: v.querySelectorAll('.tab-layer, .e08f-layer, .e69-fx').length} : null);
  };
}"""


def _print(page, n):
    page.get_by_role("button", name="Imprimer", exact=True).click()
    page.wait_for_function("(n) => window.__prints.length >= n", arg=n)
    return page.evaluate("window.__prints")[n - 1]


def _widgets(path: Path) -> tuple:
    with pymupdf.open(path) as doc:
        values = sorted((w.field_name, w.field_value) for p in doc for w in p.widgets())
        pixels = doc[0].get_pixmap(dpi=60, annots=False).samples
        return doc.page_count, values, pixels


def test_hiding_changes_neither_the_typing_nor_the_saved_pdf_nor_the_print(page, ui, tmp_path):
    writes = []
    page.route("**/api/**", lambda route: (writes.append(urlparse(route.request.url).path)
                                           if route.request.method != "GET" else None, route.continue_())[1])
    page.evaluate(PRINT_COUNTER)
    _open_form(page, ui)
    # « Choisir les pages à imprimer » unticked: « Imprimer » prints the whole document at once
    rail = page.get_by_role("navigation", name="Tâches")
    rail.get_by_role("button", name="Options", exact=True).click()
    page.locator("#panel-slot").get_by_role("checkbox", name="Choisir les pages à imprimer", exact=True).uncheck()
    rail.get_by_role("button", name="Options", exact=True).click()
    page.wait_for_function("Editor.reglage('demander_portee') === false")
    shown_print = _print(page, 1)
    assert shown_print["others"] == 0 and shown_print["imgs"], shown_print
    writes.clear()
    # hidden: only the setting is written, and a value typed in a field is written as before
    _button(page).click()
    _wait_aids(page, False)
    page.wait_for_function("Editor.reglage('aides_affichees') === false")
    _stored("aides_affichees", False)
    assert set(writes) == {"/api/options/reglages"}, writes
    writes.clear()
    field = page.locator("#form-layer").get_by_label(f.INPUTS[0], exact=True)
    field.fill("7")
    field.evaluate("(e) => e.blur()")
    expect(field).to_have_value("7")
    deadline = time.monotonic() + 10
    while "/api/overlay/field" not in writes:
        assert time.monotonic() < deadline, writes
        page.wait_for_timeout(50)
    assert set(writes) <= {"/api/overlay/field", "/api/textlayer/list"}, writes
    hidden_print = _print(page, 2)
    # shown again: the same pages printed (no change of the document between both prints)
    _button(page).click()
    _wait_aids(page, True)
    _stored("aides_affichees", True)
    shown_again = _print(page, 3)
    assert hidden_print == shown_again, (hidden_print, shown_again)
    assert hidden_print["others"] == 0
    # and the same PDF saved, shown then hidden
    shown_path = tmp_path / "affichees.pdf"
    f02.save_as(page, str(shown_path))
    _button(page).click()
    _wait_aids(page, False)
    hidden_path = tmp_path / "masquees.pdf"
    saved = page.locator(".message.success").filter(has_text="Document enregistré")
    before = saved.count()   # the message of the first save is still there: wait for a new one
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    f02.answer_path(page, str(hidden_path))
    expect(saved).to_have_count(before + 1, timeout=15000)
    hidden, shown = _widgets(hidden_path), _widgets(shown_path)
    assert hidden == shown
    assert (f.INPUTS[0], "7") in hidden[1]
