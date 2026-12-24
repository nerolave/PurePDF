"""Step 98, recette point 1: « Formulaire », section of the calculations: the mark « fx » of each button,
green on its wash, is under 4.5:1 on the light background « blanc pur »."""

from __future__ import annotations

import test_e56_options_page as opt
import test_e68_javascript as e68
import test_e98_contraste_boutons as K
from fixtures import e68_pdfs


def test_the_buttons_of_the_calculations(page, ui):
    e68._open(page, ui, e68_pdfs.human_scripts_pdf())
    ui.open_task(page, "Formulaire")
    opt.look_read(page)
    gaps = [g for g in K._gaps(page, "calculs") if "e87-go" in g]
    assert not gaps, "\n".join(gaps)
