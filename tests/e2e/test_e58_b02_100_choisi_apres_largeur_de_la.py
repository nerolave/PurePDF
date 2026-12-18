"""Step 58, defect B02: « 100 % » chosen after « Largeur de la page » opens at the width.

Defect: in « Options », « Affichage à l'ouverture », the user picks « Largeur de la page », opens a
document (it opens at the width of the page, 117 % here), then changes his mind and picks « 100 % ».
The next document opened in the same tab (the host tab after « Fermer le document », Ctrl+W, then
« Ouvrir ») opened at 117 % again, the zoom left by the width.

Rule (the whole category): a zoom set by the rule of the opening (width, whole page, two pages side by
side) never survives the way back to « 100 % » and « Une page »: the next document opens at 100 %. A
zoom the user changed by hand stays, as before the step (recette point 11).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def _options(page):
    if not page.locator("#e58-zoom").count():
        page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    expect(page.locator("#panel-slot").get_by_role("heading", name="Documents")).to_be_visible()
    return page.locator("#panel-slot")


def _pick(page, label, key, value):
    # step 59: « Zoom à l'ouverture » and « Affichage » are two lists
    _options(page).locator("select").filter(has=page.locator(f'option:text-is("{label}")')) \
        .select_option(label=label)
    page.wait_for_function("([k, v]) => Editor.reglage(k) === v", arg=[key, value])


def _reopen(page, name, words=("un", "deux", "trois")):
    page.evaluate("Editor.closeDocument()")
    page.wait_for_function("!Editor.state.doc")
    f.open_doc(page, f.words_pdf(list(words)), name)
    page.wait_for_function("(n) => Editor.state.doc && Editor.state.doc.name === n", arg=name)
    page.wait_for_timeout(500)


RULES = [
    ("Largeur de la page", "zoom_ouverture", "largeur", "100 %", "zoom_ouverture", "100"),
    ("Page entière", "zoom_ouverture", "page", "100 %", "zoom_ouverture", "100"),
    ("Deux pages côte à côte", "affichage_ouverture", "deux", "Une page", "affichage_ouverture", "une"),
]


@pytest.mark.parametrize("rule", RULES, ids=["width", "whole_page", "two_pages"])
def test_back_to_one_hundred_percent_and_one_page_opens_at_one_hundred_percent(page, rule):
    label, key, value, back_label, back_key, back_value = rule
    f.open_doc(page, f.words_pdf(["un", "deux", "trois"]), "a.pdf")
    _pick(page, label, key, value)
    _reopen(page, "b.pdf")
    # precondition: the rule gave the tab a zoom other than 100 %
    rule_zoom = page.evaluate("Editor.state.zoom")
    assert abs(rule_zoom - 1) > 0.05, f"the zoom of « {label} » is {rule_zoom}, too close to 100 % to tell"

    _pick(page, back_label, back_key, back_value)
    _reopen(page, "c.pdf")
    zoom = page.evaluate("Editor.state.zoom")
    assert zoom == 1, f"« 100 % » and « Une page » are chosen after « {label} », the document opened at {zoom}"
    expect(page.locator("#zoom-factor")).to_have_text("100 %")


def test_a_zoom_changed_by_hand_after_the_width_stays(page):
    f.open_doc(page, f.words_pdf(["un", "deux", "trois"]), "a.pdf")
    _pick(page, "Largeur de la page", "zoom_ouverture", "largeur")
    _reopen(page, "b.pdf")
    page.locator("#btn-zoom-in").click()
    by_hand = page.evaluate("Editor.state.zoom")
    _pick(page, "100 %", "zoom_ouverture", "100")
    _reopen(page, "c.pdf")
    assert page.evaluate("Editor.state.zoom") == by_hand   # the zoom of the user stays, as before the step
