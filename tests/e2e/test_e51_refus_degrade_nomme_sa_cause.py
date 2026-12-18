"""Step 51, B30: a refusal because a page paints a shading the redaction cannot erase names that
cause and its page, with no word nor value of the document.

Defect (B30, duplicate of B26): MuPDF's redaction removes no shading. A function-based shading
(``/ShadingType 1``) whose sampled function (``/FunctionType 0``) holds a picture stays whole in the
saved file. The rule of B19 now refuses such a page (cause ``unfiltered_shading``); the page must
say so in its own words, not with the message of B14 (text still readable) nor with the one of B27
(a pattern, a mask or a font).

Expected: « Rien n'a été appliqué : la page 1 dessine un dégradé que le caviardage ne sait pas
effacer, et ce dégradé resterait dans le fichier. Les zones restent en attente. », the zone pending.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from test_e51_zone_a_masquer import answer_dialogs, draw_over, open_doc, panel, start_tool, wait_marks, word_rect

APPLY = "/api/structure/redactions/apply"
SECRET = "CONFIDENTIEL"
EXPECTED = ("Rien n'a été appliqué\u00a0: la page 1 dessine un dégradé que le caviardage ne sait pas effacer, "
            "et ce dégradé resterait dans le fichier. Les zones restent en attente.")


def _stream(doc: pymupdf.Document, head: str, data: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    doc.update_stream(xref, data, compress=True)
    return xref


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    samples = bytes((x * 7 + y * 3) % 256 for y in range(20) for x in range(50))
    function = _stream(doc, "<< /FunctionType 0 /Domain [0 1 0 1] /Range [0 1] /Size [50 20]"
                            " /BitsPerSample 8 >>", samples)
    shading = doc.get_new_xref()
    doc.update_object(shading, "<< /ShadingType 1 /ColorSpace /DeviceGray /Domain [0 1 0 1]"
                               f" /Matrix [100 0 0 40 72 762] /Function {function} 0 R >>")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> /Shading << /Sh0 {shading} 0 R >> >>")
    content = (b"q 72 762 100 40 re W n /Sh0 sh Q"
               b" BT /F1 14 Tf 72 420 Td (" + SECRET.encode() + b") Tj ET")
    doc.xref_set_key(page.xref, "Contents", f"{_stream(doc, '<<>>', content)} 0 R")
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def test_a_refusal_for_a_shading_names_its_cause_and_its_page(page, ui):
    open_doc(page, ui, "degrade.pdf", _pdf())
    target = word_rect(0, SECRET)
    with document.locked() as doc:
        assert SECRET in doc[0].get_text()
    start_tool(page)
    draw_over(page, 0, target)
    wait_marks(page, 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    answer_dialogs(page)
    with page.expect_response(lambda r: r.url.endswith(APPLY)) as answer:
        panel(page).get_by_role("button", name="Tout appliquer").click()
    body = answer.value.json()
    assert answer.value.status == 422 and body.get("error") == "operation_failed", body
    assert body.get("cause") == "unfiltered_shading" and body.get("page") == 1, body
    assert SECRET not in str(body), body
    errors = page.locator("#messages .message.error")
    expect(errors).to_have_count(1)
    expect(errors.first).to_have_text(EXPECTED)
    assert SECRET not in errors.first.inner_text()
    wait_marks(page, 1)
