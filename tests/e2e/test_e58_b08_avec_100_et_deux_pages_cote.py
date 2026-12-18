"""Step 58, defect B08: a one page document keeps the zoom the opening rule set before.

Defect (close to B02, distinct): in « Options », « Affichage à l'ouverture », the zoom is « 100 % » and the
display is « Deux pages côte à côte ». A document of one page cannot show two pages: options.js then
falls back to the zoom of the setting (« Largeur de la page » and « Page entière » apply), but for
« 100 % » it does nothing, because the way back to 100 % of the fix of B02 runs only with « Une page ».
So a one page document opened in the same tab keeps the zoom a previous opening rule set (the two pages
of a former document, or the width), never 100 % as the setting says.

Expected (recette 58 point 1): the zoom chosen is « 100 % », the two pages do not apply to one page, the
document opens at 100 %, as it does when the display is « Une page » (B02 closed).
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


def _reopen(page, name, words):
    page.evaluate("Editor.closeDocument()")
    page.wait_for_function("!Editor.state.doc")
    f.open_doc(page, f.words_pdf(list(words)), name)
    page.wait_for_function("(n) => Editor.state.doc && Editor.state.doc.name === n", arg=name)
    page.wait_for_timeout(500)


@pytest.mark.parametrize("first", ["two_pages", "width"])
def test_a_one_page_document_opens_at_one_hundred_percent_with_two_pages_chosen(page, first):
    f.open_doc(page, f.words_pdf(["un", "deux", "trois"]), "a.pdf")
    if first == "two_pages":
        _pick(page, "Deux pages côte à côte", "affichage_ouverture", "deux")
    else:
        _pick(page, "Largeur de la page", "zoom_ouverture", "largeur")
    _reopen(page, "b.pdf", ("un", "deux", "trois"))
    rule_zoom = page.evaluate("Editor.state.zoom")
    assert abs(rule_zoom - 1) > 0.05, f"precondition: the rule gave the zoom {rule_zoom}, too close to 100 %"

    _pick(page, "100 %", "zoom_ouverture", "100")
    _pick(page, "Deux pages côte à côte", "affichage_ouverture", "deux")
    assert page.evaluate("Editor.reglage('zoom_ouverture')") == "100"
    _reopen(page, "seule.pdf", ("seule",))
    assert page.evaluate("Editor.state.doc.page_count") == 1
    zoom = page.evaluate("Editor.state.zoom")
    assert zoom == 1, (f"« 100 % » with « Deux pages côte à côte », a document of one page opened at {zoom}, "
                       f"the zoom the rule set for the former document ({rule_zoom})")
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
