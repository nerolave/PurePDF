"""Step 98, recette point 1: « Formulaire », « Préparer »: the name on the chosen field (a button of the
page) is white on orange at 3.58:1, in both themes."""

from __future__ import annotations

import pytest

import test_e30_detecter as e30
import test_e56_contraste as c56
import test_e56_options_page as opt
from fixtures import e30_pdfs


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_name_of_the_chosen_field_can_be_read(page, ui, theme):
    e30._prepare(page, ui, e30_pdfs.flat_form())
    opt.set_theme(page, theme)
    e30._detect_button(page).click()
    page.get_by_role("button", name="Tout créer").first.click()
    page.locator("#formprep-layer > .e29-field").first.click()
    name = page.locator(".e29-field.e29-sel .e29-name").first
    text, ground = name.evaluate("(e) => [getComputedStyle(e).color, getComputedStyle(e).backgroundColor]")
    ratio = c56.ratio(c56._rgba(text)[0], c56._rgba(ground)[0])
    assert ratio >= 4.5, f"{ratio:.2f}:1, {text} on {ground}"
