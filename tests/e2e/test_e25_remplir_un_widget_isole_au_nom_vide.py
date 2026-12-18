"""Step 25, ergonomics pass of tour 5: typing in an isolated text widget of empty name loses the text.

Defect: a text widget alone (no /Parent), of empty partial name ``/T()`` and value « Seul »,
is listed by GET /api/overlay/fields (name "", kind text) and carries a control on the page.
Since B85 of step 25 such a widget is a field alone (``_field_of`` of
``app/engine/overlay.py``). Clicking it, typing « Isole » and pressing Tab sends the value,
and ``set_field`` fails inside PyMuPDF (``widget.update``: ValueError « field name missing »):
the page shows « L'opération « Remplissage d'un champ » a échoué. », the control goes back
to « Seul » and the text typed is lost. Already so at 4b0af17 and at caf0d79 (engine probe).

Expected (point 21 of step 08, rule of B85: a widget of empty name is a field of its own,
filled like any other): the value typed is written, read back « Isole » by the API, with no
error message.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

FIELDS_JS = "async () => (await Editor.api('/api/overlay/fields')).fields"


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _pdf() -> tuple[bytes, int]:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    k = doc.get_new_xref()
    doc.update_object(k, f"<</Type/Annot/Subtype/Widget/FT/Tx/T()/V(Seul)/Rect[100 700 300 720]"
                         f"/P {page.xref} 0 R/F 4/DA(/Helv 12 Tf 0 g)>>")
    doc.xref_set_key(page.xref, "Annots", f"[{k} 0 R]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     f"<</Fields[{k} 0 R]/DA(/Helv 0 Tf 0 g)"
                     "/DR<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    data = doc.tobytes()
    doc.close()
    return data, k


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="reported out of scope of step 25 (already so on main, family of field identity closed by the pilot)")
def test_typing_in_an_isolated_widget_of_empty_name_writes_the_value(page, ui):
    data, xref = _pdf()
    ui.open_bytes(page, "seul.pdf", data)
    ui.wait_open(page, "seul.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 0")
    fields = [(x["xref"], x["name"], x["kind"], x.get("value")) for x in page.evaluate(FIELDS_JS)]
    if fields != [(xref, "", "text", "Seul")]:
        raise PreconditionError(f"the isolated widget is not listed as a text field of empty name: {fields}")
    control = page.locator(f'#form-layer [data-key="0:{xref}"]')
    box = control.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    if page.evaluate("document.activeElement && document.activeElement.dataset.key") != f"0:{xref}":
        raise PreconditionError("the click did not put the caret in the control")
    page.keyboard.press("Control+a")
    page.keyboard.type("Isole")
    page.keyboard.press("Tab")
    try:
        f.wait_fields(page, f"fields => fields.some(x => x.xref === {xref} && x.value === 'Isole')", timeout=5)
    except AssertionError:
        raise AssertionError(
            "the value typed was lost: the API still reads "
            f"{[(x['xref'], x.get('value')) for x in page.evaluate(FIELDS_JS)]}, the page says "
            f"{page.locator('#messages').inner_text()!r}") from None
    expect(control).to_have_value("Isole")
    expect(page.locator("#messages .message.error")).to_have_count(0)
