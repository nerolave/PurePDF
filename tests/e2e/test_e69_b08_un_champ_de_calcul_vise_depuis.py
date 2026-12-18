"""Step 69, recette point 8 against step 46: a field of a calculation aimed at loses its outline.

Defect: the frames of point 8 (``#form-layer .e69-input`` / ``.e69-result``, an outline) are more
specific than the outline of a field aimed at from the panel « Formulaire » (step 46,
``.e08f-layer .e46-on``, 2 px solid of the accent). A field read or filled by a calculation, aimed
at by the focus of its input in the panel, keeps its blue dashed or green frame: the page no longer
shows which field the panel names, while a field of no calculation shows the outline of the accent.
Expected: the frames are a display added to the form, they do not take away the outline of the
field aimed at; an aimed field of a calculation has the same outline as an aimed free field.
"""

from __future__ import annotations

import pymupdf

FIELDS = {"x": (60, 300, 200, 318), "r": (60, 400, 200, 418), "libre": (60, 500, 200, 518)}

OUTLINE = """(n) => { const c = [...document.querySelectorAll('#form-layer .e08f-field')].find((c) => c.e08Field.name === n);
  const b = c.e08Box || c; const s = getComputedStyle(b);
  return {aimed: b.classList.contains('e46-on'), style: s.outlineStyle, width: s.outlineWidth, color: s.outlineColor}; }"""


def _pdf() -> bytes:
    """Field « r » computed from « x »; field « libre » in no calculation."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((50, 40), "Page 1", fontsize=14)
    xrefs = {}
    for name, rect in FIELDS.items():
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(rect)
        w.field_value = ""
        doc[0].add_widget(w)
        xrefs[name] = w.xref
    doc.xref_set_key(xrefs["r"], "AA", "<</C <</S/JavaScript/JS (event.value = this.getField\\(\"x\"\\).value;)>> >>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % xrefs["r"])
    return doc.tobytes()


def _aim(page, name):
    key = page.evaluate("""(n) => [...document.querySelectorAll('#form-layer .e08f-field')]
      .find((c) => c.e08Field.name === n).dataset.key""", name)
    page.locator(f"#side .e03-form [data-key='{key}']").first.focus()
    page.wait_for_function("(k) => document.querySelector(`#form-layer [data-key='${k}']`)"
                           ".closest('.e08f-box, .e08f-field').classList.contains('e46-on')", arg=key)
    return page.evaluate(OUTLINE, name)


def test_a_field_of_a_calculation_aimed_at_shows_the_outline_of_the_aimed_field(page, ui):
    ui.open_bytes(page, "vise.pdf", _pdf())
    ui.wait_open(page, "vise.pdf", 1)
    page.wait_for_function("() => document.querySelector('#form-layer .e69-result')"
                           " && document.querySelector('#form-layer .e69-input')")
    ui.open_task(page, "Formulaire")
    free = _aim(page, "libre")
    assert free["style"] == "solid" and free["width"] == "2px", free   # precondition: step 46 outline
    bad = {}
    for name in ("x", "r"):
        got = _aim(page, name)
        if (got["style"], got["width"], got["color"]) != (free["style"], free["width"], free["color"]):
            bad[name] = got
    assert not bad, f"aimed fields of a calculation keep their frame, not the outline {free}: {bad}"
