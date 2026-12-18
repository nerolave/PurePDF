"""Round 6 ergonomics (step 23): a Type 0 font whose /W array holds an indirect reference is no longer reused.

Defect: since the fix of B76 (commit 7450ae5), ``fonts._parse_widths`` returns None for any token that is not a
number or a bracket. A width written as an indirect reference (``60000 [500 12 0 R]``, legal in a PDF array) is
such a token, so the whole font is refused: « Corriger le texte » and « Modifier le paragraphe » re-set the text in
Arial with the replacement warning, where before round 6 (tree 1976647) the font of the PDF was kept. The module
already reads indirect references for simple fonts (``_REF_OR_TOKEN``, B66).

Expected: the font is reused as with the same /W written with direct numbers (the reference resolved, or at worst
the entry skipped), as before round 6.
"""
import re

import pymupdf

from app.engine import fonts
from fixtures import e07_pdfs


class Precondition(Exception):
    pass


def _doc(reference: bool) -> pymupdf.Document:
    doc = pymupdf.open("pdf", e07_pdfs.subset_pdf())
    font = doc[0].get_fonts(full=True)[0][0]
    desc = int(re.search(r"(\d+) 0 R", doc.xref_get_key(font, "DescendantFonts")[1]).group(1))
    kind, w = doc.xref_get_key(desc, "W")
    if kind == "xref":
        w = doc.xref_object(int(w.split()[0])).strip()
    if reference:
        number = doc.get_new_xref()
        doc.update_object(number, "500")
        extra = f"{number} 0 R"
    else:
        extra = "500"
    # CID 60000 is used by no letter of the page: only the form of the array changes
    doc.xref_set_key(desc, "W", w[:-1] + f" 60000 [{extra}]]")
    return pymupdf.open("pdf", doc.tobytes())


def _plan(doc: pymupdf.Document):
    page = doc[0]
    span = next(s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]
                if "lettres" in s["text"])
    return fonts.choose(page, "lettres", span)


def test_a_width_by_indirect_reference_keeps_the_font():
    direct = _plan(_doc(reference=False))
    if direct.kind != "resource":
        raise Precondition(f"the same /W with a direct number is not reused: {direct.kind} {direct.name}")
    plan = _plan(_doc(reference=True))
    assert plan.kind == "resource", (
        f"a /W entry written as an indirect reference makes the font be replaced: {plan.kind} {plan.name}")


def _objects(doc: pymupdf.Document, *bodies: str) -> list:
    xrefs = []
    for body in bodies:
        xrefs.append(doc.get_new_xref())
        doc.update_object(xrefs[-1], body)
    return xrefs


def test_every_reference_the_grammar_allows_is_read():
    """A sub-array, a number in it, a code and a range may each be an indirect reference."""
    doc = pymupdf.open()
    num, arr, code = _objects(doc, "500", "[600 700]", "10")
    sub = _objects(doc, f"[{num} 0 R 800]")[0]
    assert fonts._parse_widths(f"[1 {arr} 0 R 5 [{num} 0 R] {code} 0 R 12 {num} 0 R 13 {sub} 0 R]",
                               doc) == {1: 0.6, 2: 0.7, 5: 0.5, 10: 0.5, 11: 0.5, 12: 0.5, 13: 0.5, 14: 0.8}


def test_a_whole_w_array_by_reference_keeps_the_font():
    doc = pymupdf.open("pdf", e07_pdfs.subset_pdf())
    font = doc[0].get_fonts(full=True)[0][0]
    desc = int(re.search(r"(\d+) 0 R", doc.xref_get_key(font, "DescendantFonts")[1]).group(1))
    kind, w = doc.xref_get_key(desc, "W")
    if kind == "xref":
        w = doc.xref_object(int(w.split()[0])).strip()
    num = _objects(doc, "500")[0]
    whole = _objects(doc, w[:-1] + f" 60000 [{num} 0 R]]")[0]
    doc.xref_set_key(desc, "W", f"{whole} 0 R")
    plan = _plan(pymupdf.open("pdf", doc.tobytes()))
    assert plan.kind == "resource", f"a /W array by reference makes the font be replaced: {plan.kind} {plan.name}"


def test_a_reference_out_of_the_grammar_refuses_the_array():
    """A dangling reference, a reference to a name, or to an array where a number or a code stands
    (an array that names itself included): the array is out of the grammar and the font is not
    reused (None). MuPDF reads an object written as a bare reference as its first number, so no
    PDF it opens holds a reference to a reference."""
    doc = pymupdf.open()
    name, num, nested = _objects(doc, "/Helvetica", "500", "[500 600]")
    loop = doc.get_new_xref()
    doc.update_object(loop, f"[{loop} 0 R]")
    dangling = doc.xref_length() + 50
    for array in (f"[1 [{dangling} 0 R]]", f"[1 {dangling} 0 R]", f"[1 [{name} 0 R]]", f"[1 2 {name} 0 R]",
                  f"[1 [500 {nested} 0 R]]", f"[1 [{nested} 0 R]]", f"[1 {loop} 0 R]", f"[{name} 0 R [500]]",
                  f"[1 2 {nested} 0 R]"):
        assert fonts._parse_widths(array, doc) is None, array
    assert fonts._parse_widths(f"[1 [{num} 0 R]]") is None  # no document: a reference reads as nothing
