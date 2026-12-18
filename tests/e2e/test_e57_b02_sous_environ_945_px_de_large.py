"""Step 57, validator t1 (ergonomics), defect B02 of the list (validator number B01): under about 945 px of width, the name of the
document leaves the top bar while the labels « Ouvrir », « Enregistrer », « Enregistrer sous »
stay.

docs/e57_guide.md (section « Barre du haut ») says: « Dans une fenêtre étroite (moins de 1024
pixels de large, par exemple ancrée sur une moitié d'écran) [...] le nom du document reste lisible
à côté de « modifié » ». Measured with « Contrat de location 2026.pdf », modified: 55 px at 960,
25 px at 930, 0 px at 900, 860 and 768 (a half screen of 1920 px at 125 % is 768 px).

Expected: at 900 px, a width under 1024 px, the name keeps at least 40 px (the bound of the test
of step 52 B09), as the guide says.
"""

from __future__ import annotations
import pytest

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

from fixtures import e53_pdfs as g

NAME = "Math.round(document.getElementById('doc-name').getBoundingClientRect().width)"


def test_the_name_of_the_document_stays_readable_at_900(page, tmp_path):
    original = tmp_path / "Contrat de location 2026.pdf"
    original.write_bytes(g.long_pdf(3))
    page.evaluate("(p) => Editor._openPath(p)", str(original))
    page.wait_for_function("() => Editor.state.doc && Editor.state.doc.pages && Editor.state.doc.pages.length === 3")
    page.evaluate("Editor.api('/api/pages/rotate', {json: {all: true, delta: 90}}).then(() => Editor.refresh())")
    page.locator("#doc-modified").wait_for(state="visible")
    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_timeout(250)
    wide = page.evaluate(NAME)
    assert wide >= 40, f"precondition: the name is readable at 1280 px ({wide} px)"
    page.set_viewport_size({"width": 900, "height": 800})
    page.wait_for_timeout(250)
    narrow = page.evaluate(NAME)
    assert narrow >= 40, f"at 900 px the name of the document is {narrow} px wide in the top bar"
