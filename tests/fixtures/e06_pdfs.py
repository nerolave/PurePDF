"""PDF files of the step 06 tests (structure, redactions, protection), built by PyMuPDF.

Fonts: the Base 14 fonts of PyMuPDF and Arial and Georgia of C:\\Windows\\Fonts;
nothing is downloaded. ``CASES`` lists the builder of each file of point 1 of the
recipe; the signed PDF is the one of step 01 (``e01_pdfs.signed_pdf``).
"""

from __future__ import annotations

import os
import re
import zlib

import pymupdf

from fixtures import e01_pdfs

FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
ARIAL = os.path.join(FONTS, "arial.ttf")
GEORGIA = os.path.join(FONTS, "georgia.ttf")

USER_PASSWORD = "ouverture-1"
OWNER_PASSWORD = "proprietaire-2"
SAME_PASSWORD = "meme-mot-3"

METADATA = {
    "title": "Rapport annuel",
    "author": "Claire Martin",
    "subject": "Bilan de l'exercice",
    "keywords": "bilan, exercice, 2025",
    "creator": "Traitement de texte",
    "producer": "Générateur PDF",
    "creationDate": "D:20250314093000+01'00'",
    "modDate": "D:20250402181500+02'00'",
}

# XMP that repeats the title and the author and carries a foreign element.
XMP = """<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">
   <dc:title><rdf:Alt><rdf:li xml:lang="x-default">Rapport annuel</rdf:li></rdf:Alt></dc:title>
   <dc:creator><rdf:Seq><rdf:li>Claire Martin</rdf:li></rdf:Seq></dc:creator>
  </rdf:Description>
  <rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/">
   <pdfaid:part>2</pdfaid:part>
   <pdfaid:conformance>B</pdfaid:conformance>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>"""

TOC = [
    [1, "Introduction", 1],
    [2, "Contexte", 2],
    [3, "Détail du contexte", 3],
    [1, "Site de l'éditeur", 0, {"kind": pymupdf.LINK_URI, "uri": "https://example.com/rapport"}],
]

# Redactions PDF: the zone of page 1 covers SECRET_WORD, that of page 2 part of the image.
SECRET_WORD = "Confidentiel"
KEPT_WORDS = ["Public", "visible"]
IMAGE_RECT = pymupdf.Rect(100, 100, 300, 300)
IMAGE_ZONE = pymupdf.Rect(150, 150, 220, 220)


def _save(doc: pymupdf.Document, **kwargs) -> bytes:
    data = doc.tobytes(garbage=3, deflate=True, **kwargs)
    doc.close()
    return data


def _image(color: tuple[int, int, int]) -> bytes:
    """A 64 x 64 RGB image: ``color`` with a dark stripe, so it is not uniform."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 64, 64), False)
    pix.set_rect(pix.irect, color)
    pix.set_rect(pymupdf.IRect(0, 28, 64, 36), (20, 20, 20))
    return pix.tobytes("png")


def full_pdf() -> bytes:
    """Three pages carrying every element of point 1 of the recipe."""
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page(width=595, height=842)
    p1, p2, p3 = doc[0], doc[1], doc[2]
    # A simple TrueType font, then reduced to its letters (ABCDEF+ prefix).
    p1.insert_font(fontname="TT", fontfile=ARIAL, set_simple=True)
    p1.insert_text((72, 100), "Rapport annuel en TrueType", fontsize=14, fontname="TT")
    p2.insert_text((72, 100), "Contexte en Helvetica", fontsize=14, fontname="helv")
    p3.insert_font(fontname="G0", fontfile=GEORGIA)
    p3.insert_text((72, 100), "Détail en Georgia", fontsize=14, fontname="G0")
    p3.insert_text((72, 130), "Helvetica aussi", fontsize=14, fontname="helv")
    red = p1.insert_image(pymupdf.Rect(72, 200, 172, 300), stream=_image((200, 30, 30)))
    p2.insert_image(pymupdf.Rect(72, 200, 172, 300), xref=red)  # drawn twice
    p3.insert_image(pymupdf.Rect(72, 200, 172, 300), stream=_image((30, 30, 200)))
    p1.add_text_annot((400, 100), "Note")
    p2.add_rect_annot(pymupdf.Rect(400, 400, 500, 450))
    p3.add_text_annot((400, 100), "Autre note")
    field = pymupdf.Widget()
    field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    field.field_name = "nom"
    field.rect = pymupdf.Rect(72, 400, 272, 420)
    p1.add_widget(field)
    doc.embfile_add("annexe.txt", b"Annexe du rapport\n", filename="annexe.txt")
    doc.set_toc(TOC)
    doc.set_metadata(METADATA)
    doc.set_xml_metadata(XMP)
    doc.subset_fonts()
    return _save(doc)


def redactions_pdf() -> bytes:
    """Two pages with pending redactions (Redact annotations not applied): one over
    a word of text on page 1, one over part of an image on page 2; page 3 has none."""
    doc = pymupdf.open()
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((72, 100), f"{KEPT_WORDS[0]} {SECRET_WORD} {KEPT_WORDS[1]}", fontsize=14,
                   fontname="helv")
    p1.insert_text((72, 140), "Ligne voisine intacte", fontsize=14, fontname="helv")
    p1.add_redact_annot(secret_rect(p1))
    p2 = doc.new_page(width=595, height=842)
    p2.insert_image(IMAGE_RECT, stream=_image((40, 160, 60)))
    p2.insert_text((72, 400), "Texte sous l'image", fontsize=14, fontname="helv")
    p2.add_redact_annot(IMAGE_ZONE)
    p3 = doc.new_page(width=595, height=842)
    p3.insert_text((72, 100), "Page sans caviardage", fontsize=14, fontname="helv")
    return _save(doc)


def secret_rect(page: pymupdf.Page) -> pymupdf.Rect:
    """Rectangle of SECRET_WORD on ``page``."""
    return next(pymupdf.Rect(w[:4]) for w in page.get_text("words") if w[4] == SECRET_WORD)


def _plain(word: str) -> pymupdf.Document:
    doc = pymupdf.open()
    for i in range(2):
        doc.new_page(width=595, height=842).insert_text((72, 100), f"{word} page {i + 1}",
                                                        fontsize=14, fontname="helv")
    doc.set_metadata({"title": f"Titre {word}", "author": "Auteur"})
    return doc


def encrypted_distinct_pdf() -> bytes:
    """AES 256, opening password and owner password distinct."""
    return _save(_plain("distinct"), encryption=pymupdf.PDF_ENCRYPT_AES_256,
                 user_pw=USER_PASSWORD, owner_pw=OWNER_PASSWORD,
                 permissions=pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY)


def encrypted_same_pdf() -> bytes:
    """AES 256, the same password opening and owning it."""
    return _save(_plain("pareil"), encryption=pymupdf.PDF_ENCRYPT_AES_256,
                 user_pw=SAME_PASSWORD, owner_pw=SAME_PASSWORD)


def restricted_pdf() -> bytes:
    """Restrictions only: an owner password, no opening password."""
    return _save(_plain("restreint"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="",
                 owner_pw=OWNER_PASSWORD, permissions=pymupdf.PDF_PERM_PRINT)


def bare_pdf() -> bytes:
    """No metadata, no bookmark."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((72, 100), "Nu", fontsize=14, fontname="helv")
    doc.set_metadata({})
    return _save(doc)


SCAN_WORD = "Quittance"


def scan_layer_pdf() -> bytes:
    """An image with an invisible text layer over it (as an OCR leaves), and a line of
    visible text under the image."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(IMAGE_RECT, stream=_image((235, 235, 225)))
    page.insert_text((120, 160), f"{SCAN_WORD} du mois", fontsize=14, fontname="helv",
                     render_mode=3)
    page.insert_text((72, 400), "Ligne de logiciel", fontsize=14, fontname="helv")
    return _save(doc)


def plain_pdf() -> bytes:
    """Two pages, not protected."""
    return _save(_plain("simple"))


_STREAM = re.compile(rb"stream\r?\n(.*?)endstream", re.S)


def file_holders(data: bytes, secret: str) -> list[str]:
    """Places of the bytes of a written PDF that hold ``secret``: the raw bytes, then
    every stream inflated (FlateDecode, object streams and xref streams included),
    each read for the plain, hex and UTF-16 forms of ``secret``, case ignored.

    Read from the bytes of the file, not through PyMuPDF: an object PyMuPDF would not
    list (unreferenced, outside the xref table) is seen too.
    """
    forms = [secret.encode("latin-1", "replace"), secret.encode("utf-16-be"),
             secret.encode().hex().encode(), secret.encode("utf-16-be").hex().encode()]
    forms = [f.lower() for f in forms]
    places = []
    if any(f in data.lower() for f in forms):
        places.append("raw bytes")
    for m in _STREAM.finditer(data):
        try:
            inflated = zlib.decompressobj().decompress(m.group(1))
        except zlib.error:
            continue
        if any(f in inflated.lower() for f in forms):
            places.append(f"stream at byte {m.start()}")
    return places


CASES = {
    "full": full_pdf,
    "redactions": redactions_pdf,
    "encrypted_distinct": encrypted_distinct_pdf,
    "encrypted_same": encrypted_same_pdf,
    "restricted": restricted_pdf,
    "bare": bare_pdf,
    "plain": plain_pdf,
    "scan_layer": scan_layer_pdf,
    "signed": e01_pdfs.signed_pdf,
}
