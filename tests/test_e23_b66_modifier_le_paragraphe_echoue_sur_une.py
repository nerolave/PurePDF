"""Step 23, security pass of round 3: "Modifier le paragraphe" fails on a simple font whose
``/FirstChar`` is an indirect reference.

Defect: ``fonts._simple_widths`` (B60, round 3) reads ``/FirstChar`` with
``float(doc.xref_get_key(xref, "FirstChar")[1])``; an indirect reference (``12 0 R``, legal
for any value of a PDF) gives a ``ValueError`` and the widths of ``/Widths`` are then
numbered from 0, one code off. MuPDF resolves the reference and draws with the true widths,
so the plan of the paragraph editor no longer matches what the page draws, and
``richtext.edit`` fails with ``operation_failed`` (``RuntimeError: letters drawn as
nothing``): the page says "L'opération « Modification du paragraphe » a échoué". Before
round 3 (11714b5) the same edit went through, the font replaced by Arial.

Expected: the paragraph is rewritten (in the font of the PDF read with its true
``/FirstChar``, or in the replacement font), its new words read back.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, fonts, richtext
from fixtures import e23_t3a_pdfs


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged() -> bytes:
    """The PDF of B60 with ``/FirstChar 1`` held in an indirect object, widths from code 1."""
    doc = pymupdf.open("pdf", e23_t3a_pdfs.simple_subset_pdf())
    font = doc[0].get_fonts(full=True)[0][0]
    widths = doc.xref_get_key(font, "Widths")[1].strip("[] ").split()
    first = doc.get_new_xref()
    doc.update_object(first, "1")
    doc.xref_set_key(font, "FirstChar", f"{first} 0 R")
    doc.xref_set_key(font, "Widths", "[" + " ".join(widths[1:]) + "]")
    return doc.tobytes()


def test_paragraph_editor_on_a_simple_font_with_an_indirect_firstchar():
    data = _forged()
    # precondition, read apart: /FirstChar is a reference and MuPDF draws the lines whole
    with pymupdf.open("pdf", data) as doc:
        font = doc[0].get_fonts(full=True)[0][0]
        kind = doc.xref_get_key(font, "FirstChar")[0]
        text = doc[0].get_text()
    if kind != "xref" or any(line not in text for line in e23_t3a_pdfs.LINES):
        raise Precondition(f"forged PDF: FirstChar {kind}, text {text!r}")
    document.open_bytes(data, name="firstchar.pdf", discard=True)
    a = richtext.analyze(0)
    block = next(b for b in a["blocks"] if "Objet" in b["text"])
    passages = [{k: s[k] for k in ("text", "size", "bold", "italic", "color")} | {"font": s["font_id"]}
                for s in block["spans"]]
    passages[-1]["text"] = passages[-1]["text"].replace("comptes", "contrats et des relevés")
    try:
        richtext.edit(0, [ln["rect"] for ln in block["lines"]], passages, revision=a["revision"],
                      align=block["align"], line_height=block.get("line_height"))
    except document.DocumentError as exc:
        raise AssertionError(f"the paragraph edit is refused: {exc.code}: {exc.detail}") from None
    with document.locked() as doc:
        assert doc[0].search_for("des contrats et des"), doc[0].get_text()


def _variant(name: str):
    """The simple font of B60 with one of its values made indirect, malformed or incoherent."""
    doc = pymupdf.open("pdf", e23_t3a_pdfs.simple_subset_pdf())
    font = doc[0].get_fonts(full=True)[0][0]
    widths = doc.xref_get_key(font, "Widths")[1].strip("[] ").split()

    def indirect(value: str) -> str:
        x = doc.get_new_xref()
        doc.update_object(x, value)
        return f"{x} 0 R"

    if name == "firstchar indirect":
        doc.xref_set_key(font, "FirstChar", indirect("0"))
    elif name == "lastchar indirect":
        doc.xref_set_key(font, "LastChar", indirect("127"))
    elif name == "widths items indirect":
        doc.xref_set_key(font, "Widths", "[" + " ".join(indirect(w) for w in widths) + "]")
    elif name == "widths array indirect":
        doc.xref_set_key(font, "Widths", indirect("[" + " ".join(widths) + "]"))
    elif name == "widths items not numbers":
        doc.xref_set_key(font, "Widths", "[" + " ".join(["/W"] + widths[1:]) + "]")
    elif name == "widths item zero":
        doc.xref_set_key(font, "Widths", "[" + " ".join(["0"] + widths[1:]) + "]")
    elif name == "widths item negative":
        doc.xref_set_key(font, "Widths", "[" + " ".join(["-500"] + widths[1:]) + "]")
    elif name == "widths too short":
        doc.xref_set_key(font, "Widths", "[" + " ".join(widths[:5]) + "]")
    elif name == "widths absent":
        doc.xref_set_key(font, "Widths", "null")
    elif name == "lastchar below firstchar":
        doc.xref_set_key(font, "FirstChar", "10")
        doc.xref_set_key(font, "LastChar", "5")
    elif name == "firstchar negative":
        doc.xref_set_key(font, "FirstChar", "-5")
    elif name == "firstchar not integer":
        doc.xref_set_key(font, "FirstChar", "0.5")
    elif name == "firstchar dangling reference":
        doc.xref_set_key(font, "FirstChar", f"{doc.xref_length() + 50} 0 R")
    elif name == "firstchar not a number":
        doc.xref_set_key(font, "FirstChar", "/Zero")
    elif name == "lastchar absent":
        doc.xref_set_key(font, "LastChar", "null")
    return doc, font


@pytest.mark.parametrize("name, reused", [
    ("firstchar indirect", True), ("lastchar indirect", True), ("widths items indirect", True),
    ("widths array indirect", True), ("widths items not numbers", False), ("widths item zero", False),
    ("widths item negative", False), ("widths too short", False), ("widths absent", False),
    ("lastchar below firstchar", False), ("firstchar negative", False), ("firstchar not integer", False),
    ("firstchar dangling reference", False), ("firstchar not a number", False), ("lastchar absent", False),
])
def test_every_value_of_a_simple_font_is_resolved_or_the_font_is_not_reused(name, reused):
    """The whole family of B66 and B67: a value of the simple font is read through its indirect
    reference, and a missing, malformed, out of range or incoherent one makes ``_simple_widths``
    give None, so the paragraph editor falls back on the replacement font instead of measuring
    a letter at a wrong width (codes 0 to 9, the first of them the one the variants change)."""
    doc, font = _variant(name)
    widths = fonts._simple_widths(doc, font, range(10))
    if reused:
        assert widths is not None and widths[0] == 0.75 and widths[1] == pytest.approx(0.277832), (name, widths)
    else:
        assert widths is None, (name, widths)
