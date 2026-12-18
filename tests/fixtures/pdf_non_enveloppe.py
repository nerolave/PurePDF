"""A PDF whose page content is not wrapped in q ... Q, as Chrome and Edge print a web page.

PyMuPDF wraps such a content (one stream "q" before it, one stream "Q" after it) the first
time show_pdf_page draws on the page; a PDF made by PyMuPDF itself is already wrapped.
"""

from __future__ import annotations

import pymupdf


def unwrapped_pdf(pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), f"Texte de la page {n + 1}", fontname="helv", fontsize=14)
        page.clean_contents()
        xref = page.get_contents()[0]
        # the content as a browser writes it: a change of the graphic state left open, no q ... Q
        doc.update_stream(xref, b"1 0 0 1 0 0 cm 0 g BT /helv 14 Tf 72 742 Td "
                          + f"(Texte de la page {n + 1})".encode("latin-1") + b" Tj ET")
    data = doc.tobytes()
    doc.close()
    check = pymupdf.open(stream=data, filetype="pdf")
    assert not check[0].is_wrapped
    check.close()
    return data
