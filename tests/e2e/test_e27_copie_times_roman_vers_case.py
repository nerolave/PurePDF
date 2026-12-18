"""Step 27, validator: a copy of « Corriger » taken on a passage in the standard font « Times-Roman »
does not take the font « Times » of the list of a case, though it is the same font.

Defect: the family of a document font is read from its name with the end « -Bold », « -Italic »
removed (pinceau.js, charsFor). « Times-Bold » gives « times » and finds « Times » of the list, but
« Times-Roman », the regular face of the same standard font (the one most PDF software writes),
gives « timesroman »: no font of the list matches, the letters keep their own font and the message
says « les lettres gardent leur police ».

Expected (recette 27, point 16): the letters take the font of the list of the same name when it is
there: « Times » (``tiro``), the standard Times of the PDF, with the message naming it.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

import test_e24_pinceau_page as e24
import test_e27_pinceau_texte as e27

TITLE = "Une ligne en Times du document"

_WORD = """(el) => { const s = [...el.querySelectorAll('.e07-span')].find((x) => x.textContent.includes('mot'));
  return s ? {text: s.textContent, font: s.dataset.font, size: Number(s.dataset.size)} : null; }"""


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 120), TITLE, fontname="tiro", fontsize=18)
    page.insert_text((72, 300), "Une autre ligne, sans rien de particulier.", fontname="helv", fontsize=11)
    return doc.tobytes()


def test_a_copy_in_times_roman_takes_times_of_the_list_in_a_case(page, ui):
    e24.open_doc(page, ui, "times.pdf", _pdf(), pages=1)
    fonts = page.evaluate("Editor.api('/api/overlay/fonts').then((d) => d.fonts.map((f) => [f.id, f.name]))")
    if ["tiro", "Times"] not in fonts:
        raise RuntimeError(f"no « Times » (tiro) in the list of a case: {fonts[:5]}")
    names = [f["name"] for f in e24.analysis(page, 0)["fonts"]]
    if not any(n.endswith("Times-Roman") for n in names):
        raise RuntimeError(f"the document font is not Times-Roman: {names}")

    e24.tool(page, ui, "Modifier le paragraphe")
    e24.open_block(page, 0, TITLE)
    e24.click_char(page, "Times", 2)
    source = e24.span(page, "Times")
    if not source["font"].startswith("page:"):
        raise RuntimeError(f"the passage is not in a font of the document: {source}")
    page.keyboard.press("Control+Shift+C")
    page.keyboard.press("Escape")
    expect(e24.zone(page)).to_have_count(0)

    e27.arm(page, ui)
    case = e27.lay(page, 0.3, 0.7, "un mot")
    field = case.get_by_role("textbox", name=e27.AREA)
    before = field.evaluate(_WORD)
    if before is None or before["font"] == "tiro":
        raise RuntimeError(f"the case already holds « mot » in Times: {before}")
    page.keyboard.press("Control+Shift+V")
    got = field.evaluate(_WORD)
    if got is None or got["size"] != float(source["size"]):
        raise RuntimeError(f"the copy was not laid on « mot »: {got} against {source}")
    told = [t for t in page.locator(".message").all_inner_texts() if "n'est pas disponible pour un texte ajouté" in t]
    assert got["font"] == "tiro", (got, told)
