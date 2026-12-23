"""Step 87: forms with calculations, built by the tests (never a file of the human)."""

from __future__ import annotations

import pymupdf


def pdf_text(text: str) -> str:
    """``text`` as a PDF hexadecimal string in UTF-16, any character allowed."""
    return "<" + (b"\xfe\xff" + text.encode("utf-16-be", "surrogatepass")).hex() + ">"


def product(a: str, b: str) -> str:
    """The simplified notation of Acrobat, with the code it writes after it."""
    return (f'/** BVCALC {a}*{b} EVCALC **/ event.value = AFMakeNumber(getField("{a}").value)'
            f' * AFMakeNumber(getField("{b}").value);')


DISCOUNT = ('var t = AFMakeNumber(this.getField("Total").value);\n'
            'if (t > 1000) { event.value = t * 0.1; } else { event.value = 0; }')


def form(pages: list[list[tuple[str, str | None]]], values: dict[str, str] | None = None,
         hidden: tuple[str, ...] = (), document_script: str | None = None, title: str = "Devis",
         rotate: int = 0) -> bytes:
    """One page per list of (field, script of calculation or None), each script in /CO in that
    order; ``document_script`` goes to /Names /JavaScript."""
    doc = pymupdf.open()
    order = []
    for n, fields in enumerate(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 50), title if not n else f"{title}, page {n + 1}", fontsize=16)
        for i, (name, script) in enumerate(fields):
            y = 80 + 36 * i
            page.insert_text((50, y + 15), name[:30], fontsize=11)
            w = pymupdf.Widget()
            w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
            w.field_name = name
            w.rect = pymupdf.Rect(200, y, 340, y + 24)
            w.text_fontsize = 11
            w.field_value = (values or {}).get(name, "")
            if name in hidden:
                w.field_display = 1
            if script is not None:
                w.field_flags = pymupdf.PDF_FIELD_IS_READ_ONLY
            page.add_widget(w)
            if script is not None:
                doc.xref_set_key(w.xref, "AA", f"<< /C << /S /JavaScript /JS {pdf_text(script)} >> >>")
                order.append(w.xref)
        if rotate:
            page.set_rotation(rotate)
    if order:
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[" + " ".join(f"{x} 0 R" for x in order) + "]")
    if document_script is not None:
        doc.xref_set_key(doc.pdf_catalog(), "Names",
                         f"<< /JavaScript << /Names [(a) << /S /JavaScript /JS {pdf_text(document_script)} >>] >> >>")
    return doc.tobytes(garbage=3, deflate=True)


def quote(document_script: str | None = None) -> bytes:
    """The form of the mock-up: Total and TVA in words, Remise of its own code on page 2."""
    return form([[("Prix", None), ("Quantité", None), ("Total", product("Prix", "Quantité")),
                  ("TVA", 'event.value = AFMakeNumber(getField("Total").value) * 0.2;')],
                 [("Remise", DISCOUNT)]],
                values={"Prix": "120", "Quantité": "3", "Total": "360", "TVA": "72"},
                document_script=document_script)
