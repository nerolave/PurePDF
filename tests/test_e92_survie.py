"""Step 92: the values a first version of the biffing left in the copy, found by the security pass:
each one stays a test. The names, accounts and dates are invented."""

from __future__ import annotations

import base64
import re
import zlib

import numpy as np
import pymupdf
import pytest

from app.engine import biffage as b
from app.engine import biffage_copie as copie
from fixtures import e05_pdfs, e92_pdfs as pdfs
from test_e92_moteur import TESSDATA, biff, words

needs_ocr = pytest.mark.skipif(not e05_pdfs.tessdata_dir(), reason="no tessdata")
IBAN = "FR48 3000 4000 0100 0000 1432 845"
BASE = ["Mme Claire VERNOLLE née le 12/03/1961", "Relevé du compte n° 14328 au 31/12/2025"]
FILL = ["Votre situation est arrêtée au 31/12/2025 et comprend les supports choisis à la souscription.",
        "Vous pouvez à tout moment modifier la répartition de votre épargne entre les supports."]


def sheet(lines=(), lay=None) -> bytes:
    """A page of ``lines``, each a text or cells [(x, text)], then what ``lay`` draws."""
    with pymupdf.open() as doc:
        page = doc.new_page()
        for k, line in enumerate([*lines, "", *FILL]):
            for x, text in [(40, line)] if isinstance(line, str) else line:
                if text:
                    page.insert_text((x, 60 + 15 * k), text, fontsize=10)
        if lay:
            lay(page)
        return doc.tobytes()


def flat(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", b.fold(text)[0])


def finder(*values) -> b.Finder:
    book = b.Book()
    return b.Finder([b.item_of(str(k), g, b.key_of(g, v), v, book) for k, (g, v) in enumerate(values)])


NAME, ACCOUNT, BIRTH = ("nom", "Mme Claire VERNOLLE"), ("compte", "14328"), ("naissance", "12/03/1961")


# ---- one text ---------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "mme vernolle", "virement vernolle", "MmeVERNOLLE", "DossierVernolle", "VERNOLLE14328", "cvernolle", "vernolle_c",
    "Mme VER-\nNOLLE a", "VERNOL\nLE", "Ver\u00ad\nnolle", "V     E     R     N     O     L     L     E", "V.E.R.N.O.L.L.E",
    "V-E-R-N-O-L-L-E", "V|E|R|N|O|L|L|E"])
def test_a_name_is_found_glued_cut_or_one_letter_per_box(text):
    assert "vernolle" not in flat(copie.replaced(text, finder(NAME)))


@pytest.mark.parametrize("name, text, kept", [
    ("M. Luc PETIT", "un petit montant", True), ("M. Luc PETIT", "Monsieur Petit", False), ("M. Luc PETIT", "M. petit", False),
    ("Mme Claire VERNOLLE", "une eau claire", True), ("M. Wei LI", "Cher Monsieur Li,", False), ("M. Wei LI", "le li", True),
    ("M. Paul MARTIN", "la Martinique", True), ("M. Yves DE GAULLE", "la date de valeur", True)])
def test_an_ordinary_word_stays_and_the_same_after_a_title_goes(name, text, kept):
    assert (copie.replaced(text, finder(("nom", name))) == text) is kept


@pytest.mark.parametrize("text", ["12-mars-1961", "1961/03/12", "12/03 /1961", "12 mars 61", "12 mar. 1961", "12/03/\n1961",
                                  "1     2     0     3     1     9     6     1", "12031961", "12 MARS 1961", "12/03/61"])
def test_a_date_of_birth_is_found_in_every_writing(text):
    out = flat(copie.replaced(f"né le {text}.", finder(BIRTH)))
    assert not re.search(r"1961|mar[s1-9]|0312|1203|61$", out), out


@pytest.mark.parametrize("text", ["Compte 14328 titres", "contrat n° 14328 parts", "1     4     3     2     8", "14_328", "14328     45 %"])
def test_an_account_beside_a_word_of_shares_is_an_account(text):
    assert "14328" not in flat(copie.replaced(text, finder(ACCOUNT)))


@pytest.mark.parametrize("text", ["14 328 parts", "14328 %", "14 328,00 €", "au 14328 euros"])
def test_a_number_of_shares_and_an_amount_with_the_digits_of_an_account_stay(text):
    assert copie.replaced(text, finder(ACCOUNT)) == text


def test_an_amount_with_the_digits_of_a_long_contract_stays():
    one = finder(("compte", "1250000"))
    assert copie.replaced("Capital 1 250 000,00 €", one) == "Capital 1 250 000,00 €"
    assert "1250000" not in copie.replaced("Contrat 1250000", one)


# ---- one page of text -------------------------------------------------------------------------

def _boxes(y, text, step=17):
    def lay(page):
        for k, c in enumerate(text):
            page.draw_rect((120 + step * k, y - 12, 120 + step * (k + 1), y + 4), width=0.5)
            page.insert_text((125 + step * k, y), c, fontsize=11)
    return lay


def _halves(page):
    """The end of the name drawn before its beginning, too small and pale for a recognition."""
    page.insert_text((60 + pymupdf.get_text_length("VER", fontsize=4), 300), "NOLLE", fontsize=4, color=(.6, .6, .6))
    page.insert_text((60, 300), "VER", fontsize=4, color=(.6, .6, .6))


def _layer_off(page):
    hidden = page.parent.add_ocg("masqué", on=False)
    page.insert_text((60, 300), "Texte masqué du dossier", fontsize=12, oc=hidden)


@needs_ocr
@pytest.mark.parametrize("lines, lay, secrets", [
    (["IBAN : " + IBAN, "Titres détenus au 31/12/2025", "", "", "Virement sur " + IBAN], None, [IBAN]),
    (["Téléphone : 06 12 34 56 78", "Titres détenus au 31/12/2025"], None, ["06 12 34 56 78"]),
    ([[(40, "Titulaire"), (200, "N° de compte titres")], [(40, "Claire VERNOLLE"), (200, "0014328")]], None, ["14328"]),
    ([[(40, "Contrat"), (240, "Poids")], [(40, "14328"), (240, "45 %")]], None, ["14328"]),
    (["Répartition"], lambda page: page.insert_text((40, 90), "14328", fontsize=10), ["14328"]),
    ([], _boxes(300, "VERNOLLE"), ["VERNOLLE"]),
    ([], _boxes(300, "12031961"), ["12031961"]),
    ([], _halves, ["NOLLE"]),
])
def test_a_value_of_a_page_leaves(lines, lay, secrets):
    made, _rows = biff(sheet([*BASE, "", *lines], lay))
    assert "leak" not in made, made
    left = flat(words(made["data"]) + pdfs.recognised(made["data"], TESSDATA, 300))
    assert [s for s in [*secrets, "VERNOLLE", "14328"] if flat(s) in left] == []


@needs_ocr
def test_what_the_page_hides_does_not_show_in_the_copy():
    made, _rows = biff(sheet(BASE, _layer_off))
    seen = b.folded(pdfs.recognised(made["data"], TESSDATA, 300) + words(made["data"]))
    assert made["report"]["as_images"] == [0] and "masque" not in seen and "releve" in seen


@needs_ocr
def test_a_note_and_its_answer_go_together():
    def lay(page):
        note = page.add_text_annot((300, 60), "Appeler Claire VERNOLLE")
        answer = page.add_text_annot((300, 60), "Fait, compte 14328")
        page.parent.xref_set_key(answer.xref, "IRT", f"{note.xref} 0 R")
    made, _rows = biff(sheet(BASE, lay))
    assert pdfs.left(made["data"]) == []


@needs_ocr
def test_bookmarks_that_follow_each_other_are_not_read_as_one_text():
    with pymupdf.open(stream=sheet(BASE), filetype="pdf") as doc:
        doc.set_toc([[1, "Dossier vernolle", 1], [1, "14328 titres", 1], [1, "Compte 14328", 1]])
        made, _rows = biff(doc.tobytes())
    with pymupdf.open(stream=made["data"], filetype="pdf") as doc:
        titles = [t for _l, t, _p in doc.get_toc()]
    assert titles[1] == "14328 titres" and "14328" not in titles[2] and "vernolle" not in titles[0].lower()


@needs_ocr
def test_a_year_is_not_an_account_and_a_frame_is_not_a_logo():
    def frame(page):
        page.draw_rect((38, 100, 300, 160), radius=0.1, color=(.1, .2, .5))
        page.insert_text((50, 130), "Votre épargne : 15 578,75", fontsize=11)
    data = sheet(["Relevé de compte 2025", "Mme Claire VERNOLLE", "Exercice 2025, clos le 31/12/2025"], frame)
    made, rows = biff(data, images=True)
    assert [f.genre for f, _new in rows] == ["nom"]
    text = words(made["data"])
    assert "Relevé de compte 2025" in text and "2025, clos le 31/12/2025" in text and "15 578,75" in text


@needs_ocr
@pytest.mark.parametrize("name, value", [("M. Jean FIGURE", None), ("M. Jean IMAGE", None), (None, "Valeur"), (None, "Image"), (None, "Page")])
def test_a_word_of_the_format_or_of_the_replacements_does_not_refuse_the_copy(name, value):
    data = sheet([name or "Relevé", "Valeur de votre contrat", "Image du fonds, Page suivante"])
    if name:
        made, rows = biff(data)
        assert rows
    else:
        read = copie.child_read(lambda *_a: None, data, TESSDATA)
        genre = b.genre_of(value)
        item = b.item_of("v", genre, b.key_of(genre, value), value, b.Book())
        made = copie.child_make(lambda *_a: None, data, TESSDATA, [item], [], [0], read["pages"])
    assert "leak" not in made, made
    assert (name or value).split()[-1] not in words(made["data"])


# ---- a scan -----------------------------------------------------------------------------------

def _scan(data: bytes, turned: int = 0) -> bytes:
    """The page as a grey picture, laid on its side when ``turned``."""
    with pymupdf.open(stream=data, filetype="pdf") as doc, pymupdf.open() as out:
        page = doc[0]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(200 / 72, 200 / 72).prerotate(turned), colorspace=pymupdf.csGRAY)
        new = out.new_page(width=pix.width * 0.36, height=pix.height * 0.36)
        new.insert_image(new.rect, stream=pix.tobytes("jpeg"))
        return out.tobytes()


def _margin(page):
    page.insert_text((585, 600), "Dossier de Claire VERNOLLE, compte 14328", fontsize=9, rotate=90)


def _upside_down(page):
    page.insert_text((500, 500), "Claire VERNOLLE, compte 14328", fontsize=12, rotate=180)


def _pale(page):
    page.insert_text((60, 400), "VERNOLLE 14328", fontsize=40, color=(.88, .88, .88))


@needs_ocr
@pytest.mark.parametrize("lay, turned", [(None, 90), (None, 180), (_margin, 0), (_upside_down, 0), (_pale, 0)])
def test_a_scan_is_read_on_its_four_sides(lay, turned):
    made, _rows = biff(_scan(sheet(BASE, lay), turned))
    assert "leak" not in made and made["report"]["unread"] == []
    with pymupdf.open(stream=made["data"], filetype="pdf") as doc:
        seen = flat(words(made["data"]))
        for side in (0, 90, 180, 270):                   # whatever way the user turns it
            doc[0].set_rotation(side)
            seen += flat(" ".join(w[1] for w in copie.recognised(doc[0], TESSDATA, 300, False)))
    assert "vernolle" not in seen and "14328" not in seen and "compte" in seen


# ---- what a picture carries beside its pixels --------------------------------------------------

SECRET = b"Claire VERNOLLE 14328"


def _jpeg(note: bytes = b"") -> bytes:
    data = pymupdf.Pixmap(pdfs.logo()).tobytes("jpeg")
    note = b"Exif\0\0" + note
    return data[:2] + b"\xff\xe1" + (len(note) + 2).to_bytes(2, "big") + note + data[2:]


def _jpx() -> bytes:
    cv2 = pytest.importorskip("cv2")
    data = cv2.imencode(".jp2", np.full((112, 334, 3), 200, np.uint8))[1].tobytes()
    return data + (len(SECRET) + 8).to_bytes(4, "big") + b"xml " + SECRET


@needs_ocr
@pytest.mark.parametrize("make, filters", [
    (lambda: zlib.compress(_jpeg(SECRET)), "[/FlateDecode/DCTDecode]"),
    (lambda: base64.a85encode(_jpeg(SECRET)) + b"~>", "[/ASCII85Decode/DCTDecode]"),
    (lambda: _jpeg() + _jpeg(SECRET), "/DCTDecode"),
    (_jpx, "/JPXDecode"),
    (lambda: zlib.compress(bytes([200]) * 334 * 112 * 3 + SECRET), "/FlateDecode"),
])
def test_a_picture_keeps_its_pixels_only(make, filters):
    def lay(page):
        doc = page.parent
        page.insert_image((60, 600, 180, 640), stream=pdfs.logo())
        xref = page.get_images()[0][0]
        doc.update_object(xref, "<</Type/XObject/Subtype/Image/Width 334/Height 112/ColorSpace/DeviceRGB/BitsPerComponent 8"
                                "/PTEX.FileName(C:/clients/VERNOLLE.png)>>")
        doc.update_stream(xref, make(), compress=False)
        doc.xref_set_key(xref, "Filter", filters)
    made, _rows = biff(sheet(BASE, lay))
    assert "leak" not in made, made
    with pymupdf.open(stream=made["data"], filetype="pdf") as doc:
        assert len(doc[0].get_images()) == 1
        for xref in range(1, doc.xref_length()):
            raw = (doc.xref_stream_raw(xref) or b"") + (doc.xref_stream(xref) or b"") if doc.xref_is_stream(xref) else b""
            assert b"VERNOLLE" not in raw and "VERNOLLE" not in doc.xref_object(xref)


@needs_ocr
def test_a_name_in_the_mask_of_a_covered_picture_is_seen():
    def lay(page):
        with pymupdf.open() as other:
            one = other.new_page(width=400, height=80)
            one.draw_rect(one.rect, fill=(0, 0, 0))
            black = one.get_pixmap(dpi=72)
            one.insert_text((20, 52), "VERNOLLE", fontsize=32, color=(1, 1, 1))
            mask = one.get_pixmap(dpi=72, colorspace=pymupdf.csGRAY)
        page.insert_image((60, 600, 260, 640), stream=pymupdf.Pixmap(black, mask).tobytes("png"))
        page.draw_rect((55, 595, 265, 645), fill=(1, 1, 1), color=None)
    made, _rows = biff(sheet(BASE, lay))
    with pymupdf.open(stream=made["data"], filetype="pdf") as doc:
        for image in doc[0].get_images():
            for xref in (image[0], image[1]):
                if xref:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(doc, xref))
                    seen = copie.read_words(pix, pix.width * .24, pix.height * .24, TESSDATA, 300)
                    assert "vernolle" not in flat(" ".join(w[1] for w in seen))


# ---- the replacements -------------------------------------------------------------------------

def test_two_accounts_of_one_bank_and_one_number_have_each_their_iban():
    book, one = b.Book(), "30004000010000001432845"
    outs = {b.shown("iban", f"FR{k:02d}{one}", book) for k in (48, 49, 50)}
    assert len(outs) == 3


def test_a_typed_replacement_of_other_words_follows_the_name():
    book = b.Book()
    b.typed("nom", b.key_of("nom", "Mme Claire VERNOLLE"), "Mme Claire VERNOLLE", "Client A du dossier", book)
    assert b.shown("nom", "Madame VERNOLLE", book) == "Madame Client A du dossier"


# ---- the last look ----------------------------------------------------------------------------

def test_the_last_look_shares_no_rule_with_the_search():
    line = b.Line("sousVERNOLLEfonds 1 4 3 2 8 77", [(k, 0, k + 1, 10) for k in range(30)])
    items = [b.item_of("n", *NAME[:1], b.key_of(*NAME), NAME[1], b.Book()), b.item_of("c", "compte", "1432877", "1432877", b.Book())]
    assert b.rests(b.PageText([line]), items) == {"n", "c"}
    other = b.Line("Une page sans rien", [(k, 0, k + 1, 10) for k in range(18)])
    assert b.rests(b.PageText([other]), items) == set()
