"""Step 30, ergonomics validator round 1: a number field of another software, in the form 1,234.56.

Defect: the field ``montant`` of tests/fixtures/e30_pdfs.py carries ``AFNumber_Format(2, 0, ...)``,
the style 0 that writes ``1,234.50`` (comma between thousands, point for decimals). In « Remplir » the
Editor shows its value in that form, but reads what is typed as if a comma were always the decimal
mark: ``1,500`` (one thousand five hundred in the form the field shows) becomes ``1.50``, and the
value shown ``1,234.50`` edited to ``1,234.75`` is refused by a message whose example (``1 234,50``) is
not the form of this field.

Expected (recette 30, point 10: a field of the PDF that carries one of these standard formats is
recognised and applied alike, a valid number is written in the form of the format): a text typed in
the very form the field shows is read in that form, so ``1,500`` holds one thousand five hundred and
``1,234.75`` is taken. Any correction that reads the form of the field passes.
"""

from __future__ import annotations

from fixtures import e30_pdfs

LIST = "#panel-form .e03-form"


def _value(page, name):
    (field,) = [f for f in page.evaluate("Editor.api('/api/overlay/fields')")["fields"] if f["name"] == name]
    return field.get("value")


def _type(page, name, text):
    control = page.locator(LIST).get_by_label(name, exact=True)
    control.fill(text)
    control.press("Enter")
    for _ in range(50):
        if page.evaluate("document.querySelectorAll('#messages .message.error').length") or _value(page, name) != "":
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(300)


def test_a_number_typed_in_the_form_the_field_shows_is_read_in_that_form(page, ui):
    ui.open_bytes(page, "formats.pdf", e30_pdfs.format_fields())
    ui.wait_open(page, "formats.pdf", 1)
    ui.open_task(page, "Formulaire")
    (montant,) = [f for f in page.evaluate("Editor.api('/api/overlay/fields')")["fields"] if f["name"] == "montant"]
    if (montant.get("format") or {}).get("type") != "number":
        raise RuntimeError(f"precondition: montant carries a number format, read {montant.get('format')}")
    # precondition: the field shows its numbers in the form 1,234.50 (style 0 of the fixture)
    _type(page, "montant", "1234")
    shown = _value(page, "montant")
    if shown != "1,234.00":
        raise RuntimeError(f"precondition: 1234 is shown 1,234.00 by the style 0, read {shown!r}")
    page.evaluate("document.querySelectorAll('#messages .message').forEach(m => m.remove())")
    # the defect: one thousand five hundred typed as the field writes it
    page.locator(LIST).get_by_label("montant", exact=True).fill("")
    _type(page, "montant", "1,500")
    assert _value(page, "montant") == "1,500.00", _value(page, "montant")
    # and the value shown, edited in its own form, is taken
    _type(page, "montant", "1,234.75")
    errors = page.evaluate("[...document.querySelectorAll('#messages .message.error')].map(m => m.innerText)")
    assert _value(page, "montant") == "1,234.75", (_value(page, "montant"), errors)
