"""PDF forms of step 29 (recette 29): forms made « by another software », written by hand.

PyMuPDF writes every field in its own way (a parent dictionary and one kid, /Helv
in each appearance, no /MK); a form received from elsewhere has other shapes: a
field that is its own widget, a parent node without widget above kids named
``a.b``, a radio group of three kids, a choice of export value distinct from its
text, a field of two widgets on two pages. These objects are written here as PDF
text, through the low level calls of PyMuPDF (``get_new_xref``, ``update_object``,
``update_stream``), so the shapes are the ones tested. No binary file in git.

Coordinates in this module are those of the PDF objects (origin bottom left).
"""

from __future__ import annotations

import pymupdf

A4 = (595, 842)
OWNER_PASSWORD = "proprietaire-e29"

# What the form of another software holds, read by the tests (name: value).
VALUES = {
    "client.nom": "Dupont",
    "client.prenom": "Jean",
    "Texte1": "Deja la",
    "accord": "Oui",
    "civilite": "Mme",
    "pays": "BE",
    "langue": "Anglais",
    "reference": "REF-42",
}
COUNTRIES = (("FR", "France"), ("BE", "Belgique"), ("CH", "Suisse"))
LANGUAGES = ("Francais", "Anglais", "Allemand")
CIVILITY = ("M", "Mme", "Autre")


def _save(doc: pymupdf.Document, **options) -> bytes:
    data = doc.tobytes(**options)
    doc.close()
    return data


def _pdf_text(text: str) -> str:
    return "(" + text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


class _Writer:
    """Raw objects of one document: each call returns the xref of the object written."""

    def __init__(self, doc: pymupdf.Document):
        self.doc = doc
        self.helv = self.obj("<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
        self.zadb = self.obj("<</Type/Font/Subtype/Type1/BaseFont/ZapfDingbats>>")
        self.fields: list[int] = []
        self.annots: dict[int, list[int]] = {}

    def obj(self, text: str) -> int:
        xref = self.doc.get_new_xref()
        self.doc.update_object(xref, text)
        return xref

    def stream(self, w: float, h: float, content: str) -> int:
        xref = self.obj(f"<</Type/XObject/Subtype/Form/BBox[0 0 {w:g} {h:g}]"
                        f"/Resources<</Font<</Helv {self.helv} 0 R/ZaDb {self.zadb} 0 R>>>>>>")
        self.doc.update_stream(xref, content.encode("latin-1"))
        return xref

    def text_ap(self, rect, text: str, size: float = 11, font: str = "Helv") -> int:
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        return self.stream(w, h, f"/Tx BMC q 0 0 0 RG 0.5 0.5 {w - 1:g} {h - 1:g} re S BT /{font} {size:g} Tf"
                                 f" 0 g 3 {(h - size) / 2 + 2:g} Td {_pdf_text(text)} Tj ET Q EMC")

    def box_ap(self, rect, on: bool, glyph: str = "4") -> int:
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        mark = f" BT /ZaDb {h - 3:g} Tf 0 g 2 2 Td ({glyph}) Tj ET" if on else ""
        return self.stream(w, h, f"q 0 0 0 RG 0.5 0.5 {w - 1:g} {h - 1:g} re S{mark} Q")

    def widget(self, page: int, rect, extra: str) -> int:
        """A widget annotation on ``page`` (its /P and the /Annots of the page are written)."""
        r = " ".join(f"{v:g}" for v in rect)
        xref = self.obj(f"<</Type/Annot/Subtype/Widget/Rect[{r}]/F 4/P {self.doc[page].xref} 0 R{extra}>>")
        self.annots.setdefault(page, []).append(xref)
        return xref

    def finish(self, extra: str = "") -> None:
        for page, xrefs in self.annots.items():
            self.doc.xref_set_key(self.doc[page].xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in xrefs) + "]")
        fields = " ".join(f"{x} 0 R" for x in self.fields)
        self.doc.xref_set_key(self.doc.pdf_catalog(), "AcroForm",
                              f"<</Fields[{fields}]/DR<</Font<</Helv {self.helv} 0 R/ZaDb {self.zadb} 0 R>>>>"
                              f"/DA(/Helv 0 Tf 0 g){extra}>>")


def _pages(doc: pymupdf.Document, titles_rotations) -> None:
    for title, rotation in titles_rotations:
        page = doc.new_page(width=A4[0], height=A4[1])
        page.insert_text((72, 60), title, fontsize=14)
        page.set_rotation(rotation)


def other_software_form() -> bytes:
    """A form of three pages written as another software writes it, values filled.

    Page 0 (not turned): ``client`` a parent node without widget, whose two kids
    are the text fields ``client.nom`` (required, tooltip, border and fill colors,
    value « Dupont ») and ``client.prenom`` (Times 10, several lines, at most 20
    characters, value « Jean »); ``Texte1`` a text field that is its own widget
    (it holds the first free name of a text field, value « Deja la »); ``accord``
    a check box of export value « Oui », ticked; ``civilite`` a radio group of
    three kids of states M, Mme, Autre, « Mme » on; ``pays`` a combo box whose
    /Opt pairs export values FR, BE, CH with the texts France, Belgique, Suisse,
    value « BE », default « FR »; ``langue`` a list box of plain options, value
    « Anglais »; and the first widget of ``reference``.
    Page 1 (turned 90 degrees): the second widget of ``reference``, a field of two
    widgets on two pages (value « REF-42 »), and ``remarque``, a text field whose
    /MK /R is 90 (empty).
    Page 2 (turned 270 degrees): ``signature_client`` an unsigned signature field
    and ``imprimer`` a push button. Every widget carries an /AP.
    """
    doc = pymupdf.open()
    _pages(doc, [("Formulaire d'un autre logiciel, page 1", 0),
                 ("Formulaire d'un autre logiciel, page 2", 90),
                 ("Formulaire d'un autre logiciel, page 3", 270)])
    w = _Writer(doc)

    client = w.obj("<</T(client)>>")
    nom_r = (72, 700, 272, 722)
    nom = w.widget(0, nom_r, f"/Parent {client} 0 R/T(nom)/FT/Tx/Ff 2/TU(Nom du client)"
                             f"/DA(/Helv 11 Tf 0 0 0 rg)/V(Dupont)/MK<</BC[0 0 1]/BG[0.9 0.9 1]>>"
                             f"/BS<</W 1/S/S>>/AP<</N {w.text_ap(nom_r, 'Dupont')} 0 R>>")
    prenom_r = (300, 680, 500, 722)
    prenom = w.widget(0, prenom_r, f"/Parent {client} 0 R/T(prenom)/FT/Tx/Ff 4096/MaxLen 20"
                                   f"/DA(/TiRo 10 Tf 0 0 0 rg)/V(Jean)"
                                   f"/AP<</N {w.text_ap(prenom_r, 'Jean', 10, 'Helv')} 0 R>>")
    doc.update_object(client, f"<</T(client)/Kids[{nom} 0 R {prenom} 0 R]>>")
    w.fields.append(client)

    t1_r = (72, 650, 272, 672)
    w.fields.append(w.widget(0, t1_r, f"/T(Texte1)/FT/Tx/DA(/Helv 11 Tf 0 g)/V(Deja la)"
                                      f"/AP<</N {w.text_ap(t1_r, 'Deja la')} 0 R>>"))

    acc_r = (72, 610, 86, 624)
    w.fields.append(w.widget(0, acc_r, f"/T(accord)/FT/Btn/V/Oui/AS/Oui/DA(/ZaDb 0 Tf 0 g)"
                                       f"/MK<</CA(4)/BC[0 0 0]>>"
                                       f"/AP<</N<</Oui {w.box_ap(acc_r, True)} 0 R"
                                       f"/Off {w.box_ap(acc_r, False)} 0 R>>>>"))

    civ = w.obj("<</T(civilite)>>")
    kids = []
    for i, state in enumerate(CIVILITY):
        r = (72 + 60 * i, 570, 86 + 60 * i, 584)
        on = state == "Mme"
        kids.append(w.widget(0, r, f"/Parent {civ} 0 R/AS/{state if on else 'Off'}/MK<</CA(l)/BC[0 0 0]>>"
                                   f"/AP<</N<</{state} {w.box_ap(r, True, 'l')} 0 R"
                                   f"/Off {w.box_ap(r, False)} 0 R>>>>"))
    doc.update_object(civ, f"<</T(civilite)/FT/Btn/Ff 49152/V/Mme/DA(/ZaDb 0 Tf 0 g)"
                           f"/Kids[{' '.join(f'{k} 0 R' for k in kids)}]>>")
    w.fields.append(civ)

    pays_r = (72, 520, 222, 542)
    opt = "".join(f"[{_pdf_text(e)}{_pdf_text(t)}]" for e, t in COUNTRIES)
    w.fields.append(w.widget(0, pays_r, f"/T(pays)/FT/Ch/Ff 131072/Opt[{opt}]/V(BE)/DV(FR)"
                                        f"/DA(/Helv 11 Tf 0 g)/AP<</N {w.text_ap(pays_r, 'Belgique')} 0 R>>"))

    langue_r = (300, 480, 450, 542)
    opts = "".join(_pdf_text(t) for t in LANGUAGES)
    w.fields.append(w.widget(0, langue_r, f"/T(langue)/FT/Ch/Opt[{opts}]/V(Anglais)/DA(/Helv 11 Tf 0 g)"
                                          f"/AP<</N {w.text_ap(langue_r, 'Anglais')} 0 R>>"))

    ref = w.obj("<</T(reference)>>")
    ref_a_r = (72, 420, 222, 442)
    ref_a = w.widget(0, ref_a_r, f"/Parent {ref} 0 R/AP<</N {w.text_ap(ref_a_r, 'REF-42')} 0 R>>")
    ref_b_r = (100, 300, 122, 450)  # tall in the unrotated page: wide on the page shown at 90 degrees
    ref_b = w.widget(1, ref_b_r, f"/Parent {ref} 0 R/MK<</R 90>>/AP<</N {w.text_ap(ref_b_r, 'REF-42')} 0 R>>")
    doc.update_object(ref, f"<</T(reference)/FT/Tx/V(REF-42)/DA(/Helv 11 Tf 0 g)/Kids[{ref_a} 0 R {ref_b} 0 R]>>")
    w.fields.append(ref)

    rem_r = (200, 300, 222, 450)
    w.fields.append(w.widget(1, rem_r, f"/T(remarque)/FT/Tx/DA(/Helv 11 Tf 0 g)/MK<</R 90>>"
                                       f"/AP<</N {w.text_ap(rem_r, '')} 0 R>>"))

    sig_r = (300, 300, 322, 450)
    w.fields.append(w.widget(2, sig_r, f"/T(signature_client)/FT/Sig/MK<</R 270>>"
                                       f"/AP<</N {w.text_ap(sig_r, '')} 0 R>>"))
    btn_r = (400, 300, 422, 400)
    w.fields.append(w.widget(2, btn_r, f"/T(imprimer)/FT/Btn/Ff 65536/MK<</CA(Imprimer)/R 270>>"
                                       f"/DA(/Helv 10 Tf 0 g)/AP<</N {w.text_ap(btn_r, 'Imprimer')} 0 R>>"))
    w.finish()
    return _save(doc, garbage=1, deflate=True)


def rotated_pages_pdf() -> bytes:
    """Four pages without any field, turned 0, 90, 180 and 270 degrees, each naming its turn."""
    doc = pymupdf.open()
    _pages(doc, [(f"Page tournee de {r} degres", r) for r in (0, 90, 180, 270)])
    return _save(doc)


def xfa_form() -> bytes:
    """A form whose /AcroForm carries an /XFA stream, with one text field ``nom``."""
    doc = pymupdf.open()
    _pages(doc, [("Formulaire XFA", 0)])
    w = _Writer(doc)
    r = (72, 700, 272, 722)
    w.fields.append(w.widget(0, r, f"/T(nom)/FT/Tx/DA(/Helv 11 Tf 0 g)/V()/AP<</N {w.text_ap(r, '')} 0 R>>"))
    xfa = w.obj("<<>>")
    doc.update_stream(xfa, b'<xdp:xdp xmlns:xdp="http://ns.adobe.com/xdp/"><template/></xdp:xdp>')
    w.finish(f"/XFA {xfa} 0 R")
    return _save(doc)


def no_field_pdf() -> bytes:
    """One page of text, without any field nor /AcroForm."""
    doc = pymupdf.open()
    _pages(doc, [("Un PDF sans aucun champ", 0)])
    return _save(doc)


def protected_form() -> bytes:
    """``other_software_form`` protected by an owner password (``OWNER_PASSWORD``),
    opened without password; its permissions allow printing and copying only, so
    neither filling nor changing the form (no annotate, no form, no modify bit)."""
    doc = pymupdf.open(stream=other_software_form(), filetype="pdf")
    return _save(doc, encryption=pymupdf.PDF_ENCRYPT_AES_128, user_pw="", owner_pw=OWNER_PASSWORD,
                 permissions=pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY)


PNG_RECT = (72, 100, 172, 200)  # rectangle of the image, in points of the page (origin top left)
CONTENT_TEXT = "Contrat de location, texte du document"


def content_pdf() -> bytes:
    """One page with a text (``CONTENT_TEXT``), an image (a red square at ``PNG_RECT``)
    and one text field ``ville`` (value « Lyon »), made by PyMuPDF: point 20 of the recipe."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_text((72, 60), CONTENT_TEXT, fontsize=14)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
    pix.set_rect(pix.irect, (220, 20, 20))
    page.insert_image(pymupdf.Rect(PNG_RECT), stream=pix.tobytes("png"))
    widget = pymupdf.Widget()
    widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    widget.field_name = "ville"
    widget.rect = pymupdf.Rect(72, 300, 272, 322)
    widget.field_value = "Lyon"
    page.add_widget(widget)
    return _save(doc)
