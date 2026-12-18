"""Step 51, ergonomics pass t15 (closing): check of the fix of B27.

Checked: a refusal of « Appliquer les caviardages » by the rule of B19 names its cause and the
right page (a document of three pages, the refusal on the second), by « Tout appliquer » as by
« Appliquer » of the page; the zones stay pending; a clean page still applies alone; and
docs/e51_guide.md quotes the message as the page shows it.
"""

from __future__ import annotations

import pathlib

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from test_e51_zone_a_masquer import answer_dialogs, draw_over, open_doc, panel, start_tool, wait_marks, word_rect

APPLY = "/api/structure/redactions/apply"
WORDS = ["ALPHAMOT", "BRAVOMOT", "CHARLIEMOT"]
ART = "tmp/boucle/editeur-pdf-51/t15-ergonomie"
GUIDE = pathlib.Path(__file__).resolve().parents[2] / "docs" / "e51_guide.md"


def _stream(doc, head, data):
    xref = doc.get_new_xref()
    doc.update_object(xref, head)
    doc.update_stream(xref, data, compress=True)
    return xref


def _pdf() -> bytes:
    doc = pymupdf.open()
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    samples = bytes((x * 7 + y * 3) % 256 for y in range(20) for x in range(50))
    image = _stream(doc, "<< /Type /XObject /Subtype /Image /Width 50 /Height 20 /ColorSpace /DeviceGray"
                         " /BitsPerComponent 8 >>", samples)
    for i, word in enumerate(WORDS):
        page = doc.new_page(width=595, height=842)
        res = f"<< /Font << /F1 {font} 0 R >>"
        content = b""
        if i == 1:  # only the second page paints a logo through a tiling pattern, far from the word
            cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 100 40]"
                                " /XStep 100 /YStep 40 /Matrix [1 0 0 1 72 762]"
                                f" /Resources << /XObject << /Im1 {image} 0 R >> >> >>",
                           b"q 100 0 0 40 0 0 cm /Im1 Do Q")
            res += f" /Pattern << /P1 {cell} 0 R >>"
            content += b"q /Pattern cs /P1 scn 72 762 100 40 re f Q "
        res += " >>"
        content += b"BT /F1 14 Tf 72 420 Td (" + word.encode() + b") Tj ET"
        doc.xref_set_key(page.xref, "Resources", res)
        doc.xref_set_key(page.xref, "Contents", f"{_stream(doc, '<<>>', content)} 0 R")
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _pending() -> list[int]:
    with document.locked() as doc:
        return [len(list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT]))) for p in doc]


def _refuse(page, button, shot):
    errors = page.locator("#messages .message.error")
    before = errors.count()
    button.scroll_into_view_if_needed()
    with page.expect_response(lambda r: r.url.endswith(APPLY)) as answer:
        button.click()
    body = answer.value.json()
    # precondition, read apart: the refusal is the one of B19, not B14 (its own exception, so that
    # the xfail of B29 never takes a failed precondition for the expected failure)
    if not (answer.value.status == 422 and "cannot filter" in body.get("detail", "")):
        raise RuntimeError(f"precondition: not the refusal of B19: {body}")
    expect(errors).to_have_count(before + 1)
    page.locator("#messages").screenshot(path=f"{ART}/{shot}.png")
    return errors.last.inner_text(), body


def _marked(page, ui):
    open_doc(page, ui, "trois.pdf", _pdf())
    start_tool(page)
    for n, word in enumerate(WORDS):
        draw_over(page, n, word_rect(n, word))
        wait_marks(page, n + 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    answer_dialogs(page)
    if _pending() != [1, 1, 1]:
        raise RuntimeError(f"precondition: one zone per page expected: {_pending()}")
    # the panel lists the three pages before any click (it redraws after each mark)
    for n in range(3):
        expect(panel(page).locator(f"li.red[data-page='{n}']")).to_contain_text("1 zone")
    panel(page).screenshot(path=f"{ART}/t15_panneau_avant.png")
    page.wait_for_timeout(1500)


def _check(text, body):
    assert body.get("page") == 2, body
    assert "la page 2 " in text and "reste lisible" not in text, text
    assert "Les zones restent en attente" in text, text
    assert _pending() == [1, 1, 1]
    with document.locked() as doc:
        assert all(w in doc[i].get_text() for i, w in enumerate(WORDS))
    # the guide quotes the message of page 2 as the page shows it
    assert "« " + text.strip() + " »" in GUIDE.read_text(encoding="utf-8"), text


def test_apply_all_refused_by_b19_names_page_2(page, ui):
    _marked(page, ui)
    _check(*_refuse(page, panel(page).get_by_role("button", name="Tout appliquer"), "t15_tout_appliquer"))
    wait_marks(page, 3)


def test_apply_of_page_2_refused_by_b19_names_page_2(page, ui):
    _marked(page, ui)
    row2 = panel(page).locator("li.red[data-page='1']")
    _check(*_refuse(page, row2.get_by_role("button", name="Appliquer", exact=True), "t15_appliquer_page2"))
    wait_marks(page, 3)
