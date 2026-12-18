"""PDF files and invented values of the step 51 tests (marks drawn, « Chercher et masquer »).

Every IBAN and social security number here is made by the functions below from invented
digits, their key computed (``iban`` and ``nir``), never one of a person; ``bad_iban`` and
``bad_nir`` give the same numbers with a wrong key. Mails and phones are invented too
(``exemple.fr`` and numbers of the 01 99 range kept for fiction by the ARCEP).
"""

from __future__ import annotations

import pymupdf

A4 = (595.0, 842.0)
SECRET = "CONFIDENTIEL"
KEPT = "Bonjour"
NOTE = "NOTEXSECRETE"


def _iban_key(country: str, bban: str) -> str:
    digits = "".join(str(int(c, 36)) for c in bban + country + "00")
    return f"{98 - int(digits) % 97:02d}"


def iban(country: str = "FR", bban: str = "30001000640000000000123") -> str:
    """An IBAN with a right key, grouped by four as it is printed."""
    code = country + _iban_key(country, bban) + bban
    return " ".join(code[i:i + 4] for i in range(0, len(code), 4))


def bad_iban(country: str = "FR", bban: str = "30001000640000000000123") -> str:
    good = iban(country, bban).replace(" ", "")
    key = f"{(int(good[2:4]) + 1) % 100:02d}"
    code = good[:2] + key + good[4:]
    return " ".join(code[i:i + 4] for i in range(0, len(code), 4))


def nir(body: str = "1850578006084") -> str:
    """A social security number (13 characters, 2A or 2B allowed in the department) and
    its key, written ``1 85 05 78 006 084 36``."""
    number = int(body[:5] + body[5:7].replace("2A", "19").replace("2B", "18") + body[7:])
    key = f"{97 - number % 97:02d}"
    return f"{body[0]} {body[1:3]} {body[3:5]} {body[5:7]} {body[7:10]} {body[10:13]} {key}"


def bad_nir(body: str = "1850578006084") -> str:
    good = nir(body)
    key = int(good[-2:])
    return good[:-2] + f"{(key % 96) + 1:02d}"


CORSICA = "269052B123456"  # a number of department 2B
SPLIT_IBAN = ("DE", "370400440532013000")
MAIL = "jeanne.essai@exemple.fr"
PHONE = "01 99 00 12 34"
PHONE_INTL = "+33 1 99 00 56 78"


def _save(doc: pymupdf.Document) -> bytes:
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _photo(width: int = 120, height: int = 80) -> bytes:
    """A small image of stripes, every pixel far from black and from white."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    for y in range(height):
        for x in range(width):
            pix.set_pixel(x, y, (200, 60 + (x * 3) % 120, 90 + (y * 5) % 100))
    return pix.tobytes("png")


IMAGE_RECT = pymupdf.Rect(300, 200, 420, 280)


def text_page() -> bytes:
    """One page: « Bonjour » kept, the secret word, an image and a note under the zone
    ``ZONE`` (the secret word, the left half of the image and the note)."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_text((72, 120), KEPT, fontsize=14)
    page.insert_text((72, 240), SECRET, fontsize=14)
    page.insert_image(IMAGE_RECT, stream=_photo())
    note = page.add_freetext_annot(pymupdf.Rect(72, 250, 200, 270), NOTE, fontsize=10)
    note.update()
    return _save(doc)


ZONE = pymupdf.Rect(60, 220, 360, 275)


def turned_cropped() -> bytes:
    """A page turned by 90 degrees whose CropBox does not start at 0 0, the secret word on
    it; and a plain second page."""
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    page.insert_text((150, 250), SECRET, fontsize=16)
    page.insert_text((150, 450), KEPT, fontsize=16)
    page.set_cropbox(pymupdf.Rect(50, 100, 550, 700))
    page.set_rotation(90)
    second = doc.new_page(width=A4[0], height=A4[1])
    second.insert_text((72, 120), KEPT, fontsize=14)
    return _save(doc)


def _ink_page(lines: list[tuple[str, tuple[float, float]]]) -> pymupdf.Pixmap:
    src = pymupdf.open()
    page = src.new_page(width=A4[0], height=A4[1])
    for text, at in lines:
        page.insert_text(at, text, fontsize=16, fontname="helv")
    pix = page.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    src.close()
    return pix


SCAN_LINES = [(KEPT + " Madame", (72, 150)), (SECRET + " dossier", (72, 250))]


def scan_with_ocr_layer() -> bytes:
    """A scanned page (one image, no visible text) with an invisible text layer (render
    mode 3) over its words, as an OCR writes it."""
    pix = _ink_page(SCAN_LINES)
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_image(page.rect, stream=pix.tobytes("png"))
    for text, at in SCAN_LINES:
        page.insert_text(at, text, fontsize=16, fontname="helv", render_mode=3)
    return _save(doc)


def scan_without_text() -> bytes:
    """A scanned page with no text at all (not made searchable)."""
    pix = _ink_page(SCAN_LINES)
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_image(page.rect, stream=pix.tobytes("png"))
    return _save(doc)


def patterns() -> bytes:
    """Three pages. Page 1: an IBAN, a social security number, a mail and two phones,
    each on its line, then the same IBAN and number with a wrong key. Page 2: a scan
    without text. Page 3: an IBAN of Corsica's number cut by a line break, and a free
    expression in two cases."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    lines = [
        "IBAN : " + iban(),
        "Sécurité sociale : " + nir(),
        "Courriel : " + MAIL + ".",
        "Téléphone : " + PHONE + " ou " + PHONE_INTL,
        "Mauvais IBAN : " + bad_iban(),
        "Mauvais numéro : " + bad_nir(),
    ]
    for i, line in enumerate(lines):
        page.insert_text((60, 100 + 30 * i), line, fontsize=11)
    doc.insert_pdf(pymupdf.open("pdf", scan_without_text()))
    third = doc.new_page(width=A4[0], height=A4[1])
    split = iban(*SPLIT_IBAN)
    head, tail = split[:14], split[15:]  # cut between two groups of four
    third.insert_text((60, 100), "Virement vers " + head, fontsize=11)
    third.insert_text((60, 116), tail + " le mardi.", fontsize=11)
    corsica = nir(CORSICA)
    third.insert_text((60, 160), "Né en Corse : " + corsica, fontsize=11)
    third.insert_text((60, 200), "Le Dossier Rouge est rangé ; le dossier rouge aussi.", fontsize=11)
    return _save(doc)


VISIBLE = "ZORGLUB"      # drawn on the page
ACTUAL = "AUTRECHOSE"    # the /ActualText of its marked content, read instead by get_text
VISIBLE_RECT = (60, 570, 400, 615)  # a zone over VISIBLE, away from KEPT


def actualtext_mismatch() -> bytes:
    """A page that draws VISIBLE inside a marked content whose /ActualText is ACTUAL (B11),
    KEPT above it. Case of the probe of tour 4 (t4-developpeur/probe_actualtext.py)."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_text((72, 100), KEPT, fontsize=14)
    page.insert_font(fontname="helv")
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, f"/Span <</MCID 0 /ActualText ({ACTUAL})>> BDC BT /helv 20 Tf 72 240 Td "
                            f"({VISIBLE}) Tj ET EMC".encode())
    doc.xref_set_key(page.xref, "Contents", f"[{page.get_contents()[0]} 0 R {xref} 0 R]")
    return _save(doc)


MARKED = "ZORGLUB"  # drawn on the page and repeated by the texts of its marked content (B13)
MARKED_TEXTS = f"/ActualText ({MARKED}) /Alt ({MARKED} alt) /E ({MARKED} e) /T ({MARKED} t)"
MARKED_VARIANTS = ("inline", "named", "named_direct", "dp", "form_inline", "form_named")


def _set_resource(doc: pymupdf.Document, xref: int, key: str, value: str) -> None:
    """Put ``value`` at /Resources/``key`` of the object ``xref``, through an indirect
    /Resources when it has one."""
    kind, val = doc.xref_get_key(xref, "Resources")
    if kind == "xref":
        doc.xref_set_key(int(val.split()[0]), key, value)
    else:
        doc.xref_set_key(xref, "Resources/" + key, value)


def marked_content(variant: str) -> bytes:
    """A page that draws MARKED inside a marked content whose property list carries
    MARKED_TEXTS (/ActualText the same as the visible word), KEPT above it, out of any zone.

    ``variant``: ``inline`` (``/Span << ... >> BDC`` in the page content), ``named``
    (``/Span /P1 BDC``, /P1 in /Resources /Properties pointing at an object), ``named_direct``
    (/P1 a direct dictionary of /Properties), ``dp`` (inline BDC plus two DP points, one inline,
    one named), ``form_inline`` and ``form_named`` (the same drawn by a Form XObject the page
    paints, its own /Properties for the named one). Each property list keeps an /MCID."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_text((72, 100), KEPT, fontsize=14)
    font = page.insert_font(fontname="helv")
    draw = f"BT /helv 20 Tf 72 602 Td ({MARKED}) Tj ET"
    inline = f"/Span <</MCID 0 {MARKED_TEXTS}>> BDC\n{draw}\nEMC"
    named = f"/Span /P1 BDC\n{draw}\nEMC"
    props = doc.get_new_xref()
    doc.update_object(props, f"<< /MCID 0 {MARKED_TEXTS} >>")
    owner, body = page.xref, inline
    if variant in ("form_inline", "form_named"):
        owner = doc.get_new_xref()
        doc.update_object(owner, f"<< /Type /XObject /Subtype /Form /BBox [0 0 {A4[0]} {A4[1]}] "
                                 f"/Resources << /Font << /helv {font} 0 R >> >> >>")
        doc.update_stream(owner, (inline if variant == "form_inline" else named).encode())
        _set_resource(doc, page.xref, "XObject", f"<< /Fm1 {owner} 0 R >>")
        body = "q /Fm1 Do Q"
    elif variant == "named":
        body = named
    elif variant == "named_direct":
        body = named
        doc.update_object(props, "<<>>")
        _set_resource(doc, page.xref, "Properties", f"<< /P1 << /MCID 0 {MARKED_TEXTS} >> >>")
    elif variant == "dp":
        body = f"/Note <</Alt ({MARKED} dp)>> DP\n/Note /P1 DP\n{inline}"
    if variant in ("named", "dp", "form_named"):
        if owner == page.xref:
            _set_resource(doc, page.xref, "Properties", f"<< /P1 {props} 0 R >>")
        else:
            doc.xref_set_key(owner, "Resources/Properties", f"<< /P1 {props} 0 R >>")
    first = page.get_contents()[0]
    doc.update_stream(first, doc.xref_stream(first) + b"\nq " + body.encode() + b"\nQ")
    return _save(doc)


CASES = {
    "text": text_page,
    "turned": turned_cropped,
    "scan_ocr": scan_with_ocr_layer,
    "scan": scan_without_text,
    "patterns": patterns,
}
