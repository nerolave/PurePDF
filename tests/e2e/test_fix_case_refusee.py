"""Fix case-refusee: a check box the PDF cannot show ticked says why, and the way out.

Defect (found on 2026-11-18 while trying the instruction of the message field_no_appearance):
a check box widget without appearance is listed inert (read only, tests/test_e08_b16_...).
The page draws it disabled; a click on it does nothing and says nothing. The message
« Ce PDF ne permet pas de cocher cette case. Posez-y une coche avec l'outil « Cocher ». »
never reaches the user, who sees a box that does not react.

Expected: a click on such a box, no tool in use, shows that message once. With the tool
« Cocher » in use, the click still places a mark there (the way out the message gives),
and no message about the box is added. An ordinary read-only box stays silent as before.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pymupdf
from playwright.sync_api import expect

_spec = importlib.util.spec_from_file_location(
    "b16", Path(__file__).resolve().parents[1] / "test_e08_b16_un_widget_de_case_sans_apparence.py")
_b16 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_b16)

MESSAGE = "Ce PDF ne permet pas de cocher cette case\u00a0: cochez-la avec l'outil « Cocher »."
DY = 400  # the boxes moved down the page, out of the floating bar of a tool


def _pdf_low() -> bytes:
    """The PDF of test_e08_b16 (a box « choix » with one widget without appearance), boxes lower."""
    doc = pymupdf.open(stream=_b16._pdf(), filetype="pdf")
    for xref, _kind, _ in doc[0].annot_xrefs():
        a, b, c, d = [float(v) for v in doc.xref_get_key(xref, "Rect")[1].strip("[]").split()]
        doc.xref_set_key(xref, "Rect", f"[{a} {b - DY} {c} {d - DY}]")
    data = doc.tobytes()
    doc.close()
    return data


def _readonly_pdf() -> bytes:
    """An ordinary read-only check box: it has its appearance, it is read only by its flag."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
    w.field_name = "verrou"
    w.rect = pymupdf.Rect(110, 450, 126, 466)
    w.field_flags = pymupdf.PDF_FIELD_IS_READ_ONLY
    page.add_widget(w)
    data = doc.tobytes()
    doc.close()
    return data


def _broken_box(page):
    return page.locator("#viewer .e08f-box").filter(has=page.locator("input[aria-readonly=true]")).first


def test_a_click_on_a_box_without_appearance_says_why(page, ui):
    ui.open_bytes(page, "sans_apparence.pdf", _pdf_low())
    ui.wait_open(page, "sans_apparence.pdf", 1)
    box = _broken_box(page)
    expect(box).to_be_visible()
    box.click()
    expect(page.locator(".message").filter(has_text=MESSAGE)).to_have_count(1)
    expect(page.locator("#doc-modified")).to_be_hidden()


def test_the_tool_cocher_still_marks_that_box_without_the_message(page, ui):
    ui.open_bytes(page, "sans_apparence.pdf", _pdf_low())
    ui.wait_open(page, "sans_apparence.pdf", 1)
    where = _broken_box(page).bounding_box()
    ui.click_command(page, "Cocher")
    # the page image takes the clicks while the tool is in use: a mouse click at the box
    page.mouse.click(where["x"] + where["width"] / 2, where["y"] + where["height"] / 2)
    expect(page.locator(".message").last).to_contain_text("la marque est posée au point cliqué")
    page.get_by_role("button", name="Écrire les marques").click()
    expect(page.locator(".message.success").last).to_contain_text("1 marque écrite")
    expect(page.locator(".message").filter(has_text=MESSAGE)).to_have_count(0)


def test_an_ordinary_read_only_box_stays_silent(page, ui):
    ui.open_bytes(page, "verrou.pdf", _readonly_pdf())
    ui.wait_open(page, "verrou.pdf", 1)
    box = _broken_box(page)
    expect(box).to_be_visible()
    box.click()
    page.wait_for_timeout(500)
    expect(page.locator(".message").filter(has_text=MESSAGE)).to_have_count(0)
