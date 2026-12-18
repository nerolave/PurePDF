"""Step 51, ergonomics pass t17 (closing): check of the refusal of a page with a plain gradient.

Checked: a document of two pages, the second with an ordinary axial gradient (ShadingType 2) as
its background, one zone per page. « Tout appliquer » is refused (wanted, B30); the message names
the gradient and page 2, quotes the guide word for word, and the zones stay pending; page 1 then
applies alone (a first 409 « Le document a changé entre-temps » is B29, known and deferred, and is
retried once); docs/e51_guide.md says in one plain sentence that such a page is refused.
"""

from __future__ import annotations

import pathlib

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from test_e51_zone_a_masquer import answer_dialogs, draw_over, open_doc, panel, start_tool, wait_marks, word_rect

APPLY = "/api/structure/redactions/apply"
WORDS = ["ALPHAMOT", "BRAVOMOT"]
ART = "tmp/boucle/editeur-pdf-51/t17-ergonomie"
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
    for i, word in enumerate(WORDS):
        page = doc.new_page(width=595, height=842)
        res = f"<< /Font << /F1 {font} 0 R >>"
        content = b""
        if i == 1:  # a plain axial gradient as the background of the whole page
            sh = doc.get_new_xref()
            doc.update_object(sh, "<< /ShadingType 2 /ColorSpace /DeviceRGB /Coords [0 0 0 842]"
                                  " /Function << /FunctionType 2 /Domain [0 1] /C0 [1 1 1] /C1 [0.8 0.9 1] /N 1 >>"
                                  " /Extend [true true] >>")
            res += f" /Shading << /Sh0 {sh} 0 R >>"
            content += b"q 0 0 595 842 re W n /Sh0 sh Q "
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


def test_apply_all_with_an_axial_background_on_page_2(page, ui):
    open_doc(page, ui, "degrade_axial.pdf", _pdf())
    start_tool(page)
    for n, word in enumerate(WORDS):
        draw_over(page, n, word_rect(n, word))
        wait_marks(page, n + 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    answer_dialogs(page)
    if _pending() != [1, 1]:
        raise RuntimeError(f"precondition: one zone per page expected: {_pending()}")
    for n in range(2):
        expect(panel(page).locator(f"li.red[data-page='{n}']")).to_contain_text("1 zone")
    page.wait_for_timeout(1500)
    errors = page.locator("#messages .message.error")
    button = panel(page).get_by_role("button", name="Tout appliquer")
    with page.expect_response(lambda r: r.url.endswith(APPLY)) as answer:
        button.click()
    body = answer.value.json()
    expect(errors).to_have_count(1)
    text = errors.last.inner_text().strip()
    page.locator("#messages").screenshot(path=f"{ART}/t17_tout_appliquer.png")
    panel(page).screenshot(path=f"{ART}/t17_panneau_apres_refus.png")
    print("\nSTATUS", answer.value.status, "BODY", body)
    print("TEXT", text)
    print("PENDING", _pending())
    assert answer.value.status == 422 and body.get("page") == 2, body
    assert "la page 2 dessine un dégradé" in text, text
    assert "Les zones restent en attente" in text, text
    assert _pending() == [1, 1]
    with document.locked() as doc:
        assert all(w in doc[i].get_text() for i, w in enumerate(WORDS))
    guide = GUIDE.read_text(encoding="utf-8")
    assert "« " + text + " »" in guide, text
    assert "il refuse de caviarder cette page" in guide
    # page 1 applies alone; a first stale answer is B29, known and deferred
    row1 = panel(page).locator("li.red[data-page='0']")
    statuses = []
    for _ in range(2):
        row1.scroll_into_view_if_needed()
        with page.expect_response(lambda r: r.url.endswith(APPLY)) as answer:
            row1.get_by_role("button", name="Appliquer", exact=True).click()
        statuses.append(answer.value.status)
        if answer.value.status == 200:
            break
        page.wait_for_timeout(800)
    page.locator("#messages").screenshot(path=f"{ART}/t17_page1_seule.png")
    panel(page).screenshot(path=f"{ART}/t17_panneau_apres_page1.png")
    print("STATUSES", statuses, "LAST", page.locator("#messages .message").last.inner_text())
    print("PENDING2", _pending())
    assert statuses[-1] == 200, statuses
    expect(page.locator("#messages .message.success").last).to_contain_text("Caviardages appliqués")
    assert _pending() == [0, 1]
    with document.locked() as doc:
        assert WORDS[0] not in doc[0].get_text() and WORDS[1] in doc[1].get_text()
    expect(panel(page).locator("li.red[data-page='1']")).to_contain_text("1 zone")
