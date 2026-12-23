"""Invented statements for the tests of step 92: no person, account nor address here exists."""

from __future__ import annotations

import io

import pymupdf

NAME, ACCOUNT, OTHER = "Mme Claire VERNOLLE", "14328", "0009-4477-12"
IBAN = "FR48 3000 4000 0100 0000 1432 845"
# what must be nowhere in a copy: as written, without its spaces
SECRETS = ("Claire", "VERNOLLE", "14328", "0009-4477-12", "FR48 3000 4000 0100 0000 1432 845", "12 rue des Lilas",
           "75012 PARIS", "12/03/1961", "Durand", "claire.vernolle@mail.test", "06 12 34 56 78")
KEPT = ("FR0010315770", "125,4567", "Fonds Monde", "1 250,75", "45 %", "2 000 parts")


def logo(text: str = "") -> bytes:
    """A small picture, with ``text`` on it."""
    with pymupdf.open() as doc:
        page = doc.new_page(width=120, height=40)
        page.draw_rect(page.rect, fill=(0.1, 0.3, 0.7), color=None)
        page.draw_circle((20, 20), 12, fill=(1, 0.8, 0), color=None)
        if text:
            page.insert_text((38, 25), text, fontsize=13, color=(1, 1, 1))
        return page.get_pixmap(dpi=200).tobytes("png")


def _first(page: pymupdf.Page) -> None:
    text = lambda x, y, t, **k: page.insert_text((x, y), t, **{"fontsize": 10, **k})  # noqa: E731
    page.insert_image((40, 30, 130, 60), stream=logo())
    text(330, 110, NAME)
    text(330, 124, "12 rue des Lilas")
    text(330, 138, "75012 PARIS")
    text(40, 190, "Relevé de situation du compte n° 14328 au 31/12/2025", fontname="hebo", fontsize=13)
    text(40, 215, "Votre conseiller : Paul Durand, 01 23 45 67 89")
    text(40, 230, "IBAN : " + IBAN)
    text(40, 245, "Chère Madame Vernolle, née le 12/03/1961, voici votre relevé.")
    text(40, 260, "Courriel claire.vernolle@mail.test, téléphone 06 12 34 56 78")
    page.draw_rect((38, 282, 560, 300), fill=(0.85, 0.9, 1), color=None)
    for x, t in ((40, "Support"), (170, "Code ISIN"), (280, "Nombre de parts"), (380, "Valeur"), (470, "Montant (€)")):
        text(x, 295, t, fontname="hebo")
    for y, row in ((315, ("Fonds Monde", "FR0010315770", "125,4567", "9,97", "1 250,75")),
                   (330, ("Fonds Europe", "FR0000120271", "14328", "1,00", "14 328,00"))):
        for x, t in zip((40, 170, 280, 380, 470), row):
            text(x, y, t)
    text(40, 360, "Soit 2 000 parts et 45 % du total de 15 578,75 €.")
    text(40, 375, "Contrat 0009-4477-12, souscripteur : VERNOLLE Claire")


def _second(page: pymupdf.Page) -> None:
    text = lambda x, y, t, **k: page.insert_text((x, y), t, **{"fontsize": 10, "fontname": "tiro", **k})  # noqa: E731
    text(40, 60, "Mouvements du compte 14 328")
    page.insert_textbox((40, 80, 200, 140), "Virement reçu de Madame Claire Vernolle sur le compte ouvert.",
                        fontsize=11, fontname="tiro")
    text(40, 170, "Virement vers le compte FR48 3000 4000")
    text(40, 183, "0100 0000 1432 845 du 02/01/2025")
    for x, t in ((40, "Banque"), (120, "Guichet"), (200, "Compte"), (300, "Clé")):
        text(x, 220, t)
    for x, t in ((40, "30004"), (120, "00001"), (200, "00000014328"), (300, "45")):
        text(x, 234, t)


def statement(**extra) -> bytes:
    """Two pages of text, a logo, a table."""
    doc = pymupdf.open()
    _first(doc.new_page())
    _second(doc.new_page())
    if extra.get("everywhere"):
        _everywhere(doc)
    data = doc.tobytes(deflate=True)
    doc.close()
    return data


def _everywhere(doc: pymupdf.Document) -> None:
    """The same values in every other place a PDF may hold them."""
    page = doc[0]
    doc.set_metadata({"title": "Relevé de Claire Vernolle", "author": "Paul Durand", "keywords": "14328"})
    doc.set_xml_metadata('<x:xmpmeta xmlns:x="adobe:ns:meta/"><a>Claire VERNOLLE 14328</a></x:xmpmeta>')
    doc.set_toc([[1, "Relevé de Claire Vernolle", 1], [2, "Compte 14328", 2]])
    doc.embfile_add("Claire Vernolle.txt", b"compte 14328", filename="Claire Vernolle.txt")
    page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(40, 250, 200, 262),
                      "uri": "mailto:claire.vernolle@mail.test"})
    page.insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(40, 180, 200, 195), "page": 1,
                      "to": pymupdf.Point(0, 0)})
    page.add_text_annot((500, 60), "Appeler Claire Vernolle au 06 12 34 56 78")
    page.add_freetext_annot((40, 400, 300, 418), "Vu avec Claire Vernolle", fontsize=10)
    page.add_highlight_annot((330, 100, 440, 114)).set_info(content="Claire Vernolle, compte 14328")
    page.add_file_annot((520, 60), b"Claire Vernolle 14328", "Claire.txt")
    field = pymupdf.Widget()
    field.field_name, field.field_type = "Claire Vernolle", pymupdf.PDF_WIDGET_TYPE_TEXT
    field.rect, field.field_value = pymupdf.Rect(40, 430, 250, 446), "Claire VERNOLLE"
    field.field_label = "Compte 14328"
    page.add_widget(field)
    hidden = pymupdf.Widget()
    hidden.field_name, hidden.field_type = "cache", pymupdf.PDF_WIDGET_TYPE_TEXT
    hidden.rect, hidden.field_value = pymupdf.Rect(300, 430, 400, 446), "14328"
    hidden.field_display = 1
    page.add_widget(hidden)
    # a script, a thumbnail, private data, tags
    script = doc.get_new_xref()
    doc.update_object(script, "<</S/JavaScript/JS(app.alert\\('Claire Vernolle 14328'\\))>>")
    doc.xref_set_key(doc.pdf_catalog(), "OpenAction", f"{script} 0 R")
    thumb = doc.get_new_xref()
    doc.update_object(thumb, "<</Width 4/Height 4/ColorSpace/DeviceGray/BitsPerComponent 8>>")
    doc.update_stream(thumb, b"Claire Vernolle!!")
    doc.xref_set_key(page.xref, "Thumb", f"{thumb} 0 R")
    doc.xref_set_key(page.xref, "PieceInfo", "<</App<</Private(Claire Vernolle 14328)>>>>")
    tags = doc.get_new_xref()
    doc.update_object(tags, "<</Type/StructTreeRoot/K<</S/P/Alt(Claire Vernolle)/ActualText(compte 14328)>>>>")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{tags} 0 R")
    # marked content with a replacement text, a form nobody paints, text out of the page, white text
    form = doc.get_new_xref()
    doc.update_object(form, "<</Type/XObject/Subtype/Form/BBox[0 0 200 50]>>")
    doc.update_stream(form, b"BT /helv 10 Tf (Claire Vernolle 14328) Tj ET")
    kind, value = doc.xref_get_key(page.xref, "Resources")
    holder, key = (int(value.split()[0]), "XObject/Unpainted") if kind == "xref" else (page.xref, "Resources/XObject/Unpainted")
    doc.xref_set_key(holder, key, f"{form} 0 R")
    page.insert_text((700, 300), "Claire Vernolle 14328", fontsize=10)
    page.insert_text((40, 470), "compte 14328 de Claire Vernolle", fontsize=10, color=(1, 1, 1))
    xref = page.get_contents()[0]
    doc.update_stream(xref, b"/Span <</ActualText (Claire Vernolle) /Autre (14328)>> BDC\n" + doc.xref_stream(xref)
                      + b"\nEMC\n")


def scanned(data: bytes, dpi: int = 200, layer: bool = False, turned: int = 0) -> bytes:
    """The same pages as pictures; ``layer``: with a hidden layer of text that holds the values."""
    out = pymupdf.open()
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for source in doc:
            pix = source.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
            page = out.new_page(width=source.rect.width, height=source.rect.height)
            page.insert_image(page.rect, stream=pix.tobytes("jpeg"))
            if layer:
                for w in source.get_text("words"):
                    page.insert_text((w[0], w[3] - 2), w[4], fontsize=9, render_mode=3)
            if turned:
                page.set_rotation(turned)
    result = out.tobytes(deflate=True)
    out.close()
    return result


def everything(data: bytes) -> str:
    """All a reader of the file may find: the text of the pages without clipping, every object,
    every stream decompressed, as Latin 1 and as UTF-16."""
    parts = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            parts.append(page.get_text("text", flags=pymupdf.TEXT_PRESERVE_WHITESPACE, clip=pymupdf.INFINITE_RECT()))
            parts += [a.info["content"] for a in page.annots()]
        parts += [title for _l, title, _p in doc.get_toc()]
        for xref in range(1, doc.xref_length()):
            try:
                parts.append(doc.xref_object(xref))
            except Exception:  # noqa: BLE001 - a free entry
                continue
            if doc.xref_is_stream(xref) and doc.xref_get_key(xref, "Length1")[0] == "null":
                raw = doc.xref_stream(xref) or b""
                parts += [raw.decode("latin-1"), raw.decode("utf-16-be", "ignore")]
    parts.append(data.decode("latin-1"))
    return "\n".join(parts)


def left(data: bytes, secrets=SECRETS) -> list[str]:
    """The secrets still in the file, whatever their capitals and spaces."""
    text = everything(data).casefold()
    tight = "".join(text.split())
    found = []
    for secret in secrets:
        low = secret.casefold()
        if low.isdigit():                                # not inside a longer number or an amount
            import re

            hits = [m for m in re.finditer(r"(?<![\d.,])" + low + r"(?![\d.,])", text)
                    if "0 r" not in text[m.end():m.end() + 4]]
            # the fund of the table holds 14 328 parts: that number stays
            if len(hits) > (1 if low == ACCOUNT else 0) * text.count("fonds europe"):
                found.append(secret)
        elif low in text or (len(low) > 8 and "".join(low.split()) in tight):
            found.append(secret)
    return found


def recognised(data: bytes, tessdata: str, dpi: int = 200) -> str:
    """The text a recognition reads on the pages, apart from the code under test."""
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        out = []
        for page in doc:
            pix = page.get_pixmap(dpi=dpi)
            with pymupdf.open(stream=io.BytesIO(pix.pdfocr_tobytes(language="fra", tessdata=tessdata)),
                              filetype="pdf") as read:
                out.append(read[0].get_text())
        return "\n".join(out)
