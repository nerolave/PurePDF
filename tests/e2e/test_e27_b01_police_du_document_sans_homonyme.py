"""Step 27, B01: the second case of point 16 had no test. A copy of « Corriger » whose font is a font of
the document with no font of the same name in the list of a case, laid in a case by Ctrl+Maj+V, leaves
the letters it reaches their own font, lays all the rest (size, colour, bold, italic, underline,
alignment, line height) and says so in French.

The document font is « Heiti » (the CJK font PyMuPDF writes under the name ``china-s``), which no font
of this PC carries; the test checks that before it starts.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

import test_e24_pinceau_page as e24
import test_e27_pinceau_texte as e27

TITLE = "Un titre du document"
TOLD = "La police du document « Heiti » n'est pas disponible pour un texte ajouté\u00a0: les lettres gardent leur police."

_WORD = """(el) => { const s = [...el.querySelectorAll('.e07-span')].find((x) => x.textContent.includes('mot'));
  return s ? {text: s.textContent, font: s.dataset.font, size: Number(s.dataset.size), color: (s.dataset.color || '').toLowerCase(),
              bold: s.dataset.bold === 'true', italic: s.dataset.italic === 'true', underline: s.dataset.underline === 'true'} : null; }"""


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 120), TITLE, fontname="china-s", fontsize=20, color=(0.8, 0, 0))
    page.insert_text((72, 300), "Une autre ligne, sans rien de particulier.", fontname="helv", fontsize=11)
    return doc.tobytes()


def _family(name: str) -> str:
    return name.lower().replace(" ", "")


def test_a_document_font_without_a_namesake_keeps_the_letters_font_and_lays_the_rest(page, ui):
    e24.open_doc(page, ui, "heiti.pdf", _pdf(), pages=1)
    fonts = page.evaluate("Editor.api('/api/overlay/fonts').then((d) => d.fonts.map((f) => f.name))")
    if any("heiti" in _family(n) for n in fonts):
        raise RuntimeError(f"a font of this PC is named like Heiti: {[n for n in fonts if 'heiti' in _family(n)]}")
    names = [f["name"] for f in e24.analysis(page, 0)["fonts"]]
    if not any("Heiti" in n for n in names):
        raise RuntimeError(f"the document font is not Heiti: {names}")

    # « Corriger »: the block takes every setting a case can lay, then the copy is taken in it
    e24.tool(page, ui, "Modifier le paragraphe")
    e24.open_block(page, 0, TITLE)
    e24.click_char(page, "titre", 2)
    for name in ("Gras", "Italique", "Souligné", "Centrer"):
        e24.bar(page).get_by_role("button", name=name, exact=True).click()
    e24.bar(page).get_by_label("Interligne").fill("1.5")
    e24.click_char(page, "titre", 2)
    source = e24.span(page, "titre")
    if not (source["font"].startswith("page:") and source["bold"] == "true" and source["italic"] == "true"
            and source["underline"] == "true"):
        raise RuntimeError(f"the block did not take the settings: {source}")
    page.keyboard.press("Control+Shift+C")
    page.keyboard.press("Escape")
    expect(e24.zone(page)).to_have_count(0)

    # « Texte »: a case, the caret on « mot », Ctrl+Maj+V
    e27.arm(page, ui)
    case = e27.lay(page, 0.3, 0.7, "un mot")
    field = case.get_by_role("textbox", name=e27.AREA)
    before = field.evaluate(_WORD)
    if before is None or before["font"].startswith("page:"):
        raise RuntimeError(f"the case does not hold « mot » in a font of its list: {before}")
    page.keyboard.press("Control+Shift+V")
    got = field.evaluate(_WORD)
    assert got["text"] == "mot", got
    assert got["font"] == before["font"], (before, got)
    assert got["size"] == float(source["size"]) and got["color"] == source["color"].lower(), (source, got)
    assert got["bold"] and got["italic"] and got["underline"], got
    shown = [s for s in e27.spans(case)]
    assert [s[0] for s in shown] == ["un ", "mot"], shown
    assert shown[0][1:] == [before["font"], before["size"], False, False, False, before["color"]], shown
    expect(e27.bar(page).get_by_role("button", name="Centrer", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(e27.bar(page).get_by_label("Interligne")).to_have_value("1.5")
    assert field.evaluate("(el) => [el.style.textAlign, el.style.lineHeight]") == ["center", "1.5"]
    expect(page.locator(".message").filter(has_text=TOLD)).to_have_count(1)

    # « Valider »: the passage written keeps the font of the case, with all the rest of the copy
    e27.bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(e27.CASE)).to_have_count(0)
    objs = e27.objects(page)
    assert len(objs) == 1, objs
    s = objs[0]["settings"]
    runs = {r["text"]: r for r in s["runs"]}
    assert set(runs) == {"un ", "mot"}, s["runs"]
    word = runs["mot"]
    assert word["font"] == before["font"], word
    assert (word["size"], word["color"].lower(), word["bold"], word["italic"], word["underline"]) == \
        (float(source["size"]), source["color"].lower(), True, True, True), word
    assert runs["un "]["font"] == before["font"] and not runs["un "]["bold"], runs["un "]
    assert s["align"] == "centre" and abs(s["line_height"] - 1.5) < 1e-9, s
