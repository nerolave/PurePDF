"""Step 51, ergonomics pass t14: when the rule of B19 refuses a page, the message tells the
user that the text under his zones stays readable, which is false, and does not say why.

Defect: a page holds an ordinary word (Helvetica, CONFIDENTIEL) and, far above it, a small
logo painted through a tiling pattern (an image in the pattern cell). The user draws a zone
over the word only, then « Tout appliquer ». The engine refuses the whole page by the rule of
B19 (``a redacted page paints an image or text the redaction cannot filter``), which is the
wanted issue; but the page shows the message of B14, « Rien n'a été appliqué : le texte sous
les zones de caviardage reste lisible dans le fichier. Les zones restent en attente. » The
word under the zone is plain text that the editor erases on any other page, and nothing under
the zone is painted by a pattern: the user is told a wrong cause, nothing about the logo or
the content of the page, and has no way to know what to change.

Expected (task of the pass: « juge seulement si l'humain comprend alors ce qui s'est passé et
ce qu'il peut faire »; docs/e51_guide.md, which gives two distinct causes): the message of a
refusal by the rule of B19 does not claim that the text under the zones stays readable, or
names the real cause (a pattern, a mask, a Type3 font, an image or a content of the page the
editor cannot erase).
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from test_e51_zone_a_masquer import answer_dialogs, draw_over, open_doc, panel, start_tool, wait_marks, word_rect

APPLY = "/api/structure/redactions/apply"
SECRET = "CONFIDENTIEL"
LOGO = pymupdf.Rect(72, 40, 172, 80)    # top-down, far above the word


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
    image = _stream(doc, "<< /Type /XObject /Subtype /Image /Width 50 /Height 20 /ColorSpace /DeviceGray"
                         " /BitsPerComponent 8 >>", samples)
    # a logo painted by a tiling pattern at the top of the page (PDF y 762..802)
    cell = _stream(doc, "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 100 40]"
                        " /XStep 100 /YStep 40 /Matrix [1 0 0 1 72 762]"
                        f" /Resources << /XObject << /Im1 {image} 0 R >> >> >>",
                   b"q 100 0 0 40 0 0 cm /Im1 Do Q")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> /Pattern << /P1 {cell} 0 R >> >>")
    content = (b"q /Pattern cs /P1 scn 72 762 100 40 re f Q"
               b" BT /F1 14 Tf 72 420 Td (" + SECRET.encode() + b") Tj ET"
               b" BT /F1 12 Tf 72 300 Td (Texte ordinaire de la page) Tj ET")
    doc.xref_set_key(page.xref, "Contents", f"{_stream(doc, '<<>>', content)} 0 R")
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def test_a_refusal_by_the_rule_of_b19_does_not_say_the_text_under_the_zones_stays_readable(page, ui, tmp_path):
    data = _pdf()
    open_doc(page, ui, "logo.pdf", data)
    target = word_rect(0, SECRET)
    # precondition, read apart: the word is plain text, the zone is far from the pattern
    with document.locked() as doc:
        assert SECRET in doc[0].get_text()
    assert not target.intersects(LOGO), (target, LOGO)
    start_tool(page)
    draw_over(page, 0, target)
    wait_marks(page, 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    answer_dialogs(page)
    with page.expect_response(lambda r: r.url.endswith(APPLY)) as answer:
        panel(page).get_by_role("button", name="Tout appliquer").click()
    # precondition: the refusal is the wanted one of B19, not the one of B14
    body = answer.value.json()
    assert answer.value.status == 422 and body.get("error") == "operation_failed", body
    assert "cannot filter" in body.get("detail", ""), body
    errors = page.locator("#messages .message.error")
    expect(errors).to_have_count(1)
    page.locator("#messages").screenshot(
        path="tmp/boucle/editeur-pdf-51/t14-ergonomie/refus_b19_message.png")
    text = errors.first.inner_text()
    false_claim = "reste lisible" in text
    real_cause = any(w in text.lower() for w in ("motif", "masque", "police", "type3", "image", "contenu de la page"))
    assert not false_claim or real_cause, (
        "the refusal by the rule of B19 tells the user that the text under his zones stays readable, "
        "with no word of the real cause: " + text)
