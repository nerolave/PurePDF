"""Step 64, ergonomics validator t1: between 960 and 1023 px of width, the top bar shows less of the
name of the document than one pixel under, at 959 px.

Under 960 px the buttons of the top bar show their icon only (step 64, app.css, fix of 57/B02), and
« Contrat de location 2026.pdf », modified, gets 176 px, its whole width. From 960 px the labels
come back and the name shrinks to 55 px at 960, 75 px at 980, 95 px at 1000 (« Contra… »): widening
a window narrows the name, three times less room one pixel apart. docs/e57_guide.md, « Barre du
haut », says that in a window under 1024 px the name of the document stays readable.

Expected: a wider window never gives the name less room than a narrower one; at 980 px the name is
at least as wide as at 959 px (or shown whole).
"""

from __future__ import annotations

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

from fixtures import e53_pdfs as g


class PreconditionError(Exception):
    pass


NAME = "[Math.round(document.getElementById('doc-name').getBoundingClientRect().width), document.getElementById('doc-name').scrollWidth]"


def _name_at(page, width):
    page.set_viewport_size({"width": width, "height": 800})
    page.wait_for_timeout(250)
    return page.evaluate(NAME)


def test_a_wider_window_does_not_narrow_the_name_of_the_document(page, tmp_path):
    original = tmp_path / "Contrat de location 2026.pdf"
    original.write_bytes(g.long_pdf(3))
    page.evaluate("(p) => Editor._openPath(p)", str(original))
    page.wait_for_function("() => Editor.state.doc && Editor.state.doc.pages && Editor.state.doc.pages.length === 3")
    page.evaluate("Editor.api('/api/pages/rotate', {json: {all: true, delta: 90}}).then(() => Editor.refresh())")
    page.locator("#doc-modified").wait_for(state="visible")
    narrow, _ = _name_at(page, 959)
    if narrow < 40:
        raise PreconditionError(f"the name is readable at 959 px ({narrow} px)")
    wider, whole = _name_at(page, 980)
    assert wider >= narrow or wider >= whole, (
        f"the name of the document is {wider} px wide at 980 px, against {narrow} px at 959 px (whole: {whole} px)")
