"""Step 92, the engine (recette 92, points 2 to 5 and 8): what is found, what the copy holds, what
the reading again refuses. The pages are read and written in this process, without a child."""

from __future__ import annotations

import io
import re

import pymupdf
import pytest

from app.engine import biffage as b
from app.engine import biffage_copie as copie
from fixtures import e05_pdfs, e92_pdfs as pdfs

TESSDATA = str(e05_pdfs.tessdata_dir() or "")
pytestmark = pytest.mark.skipif(not TESSDATA, reason="no tessdata")
quiet = lambda *_a: None  # noqa: E731


def biff(data: bytes, amounts: bool = False, images: bool = False, only=None) -> tuple[dict, list]:
    """The whole way, every value found ticked: (what child_make gives, [(found, shown)])."""
    read = copie.child_read(quiet, data, TESSDATA)
    texts = [b.PageText([b.Line(*line) for line in p["lines"]]) for p in read["pages"]]
    book = b.Book()
    book.avoid_texts(view[0] for t in texts for view in t.views)
    items, rows = [], []
    for k, f in enumerate(b.detect(texts)):
        if (f.genre == "montant" and not amounts) or (only and f.genre not in only):
            continue
        items.append(b.item_of(str(k), f.genre, f.key, f.value, book))
        rows.append((f, b.shown(f.genre, f.value, book)))
    made = copie.child_make(quiet, data, TESSDATA, items, [p["id"] for p in read["pictures"]] if images else [],
                            list(range(len(texts))), read["pages"])
    return made, rows


def words(data: bytes) -> str:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return "\n".join(page.get_text(sort=True) for page in doc)


# ---- what is found ----------------------------------------------------------------------------

def test_every_kind_is_found_and_the_shares_are_not():
    read = copie.child_read(quiet, pdfs.statement(), TESSDATA)
    found = b.detect([b.PageText([b.Line(*line) for line in p["lines"]]) for p in read["pages"]])
    got = {(f.genre, f.value) for f in found}
    assert {("nom", pdfs.NAME), ("conseiller", "Paul Durand"), ("compte", "14328"), ("compte", pdfs.OTHER),
            ("naissance", "12/03/1961"), ("adresse", "12 rue des Lilas"), ("adresse", "75012 PARIS"),
            ("telephone", "06 12 34 56 78"), ("courriel", "claire.vernolle@mail.test"), ("iban", pdfs.IBAN)} <= got
    values = " | ".join(v for _g, v in got)
    for kept in ("FR0010315770", "125,4567", "2 000", "45", "Fonds"):
        assert kept not in re.split(r" \| ", values)


@pytest.mark.parametrize("written, same", [
    ("Mme Claire VERNOLLE", "Vernolle Claire"), ("Clâire  Vernolle", "CLAIRE VERNOLLE")])
def test_a_name_has_one_key_word_by_word(written, same):
    book = b.Book()
    first, second = b.shown("nom", written, book), b.shown("nom", same, book)
    assert set(b.words_of(first)) == set(b.words_of(second)) and not {"claire", "vernolle"} & set(b.words_of(first))


def test_a_date_and_a_number_have_one_key_whatever_their_writing():
    assert b.key_of("naissance", "12/03/1961") == b.key_of("naissance", "12 mars 1961") == "1961-03-12"
    assert b.key_of("compte", "00 014 328") == b.key_of("compte", "14328")
    assert b.key_of("telephone", "+33 6 12 34 56 78") == b.key_of("telephone", "06.12.34.56.78")


@pytest.mark.parametrize("text", ["12 mars 1961", "12.03.1961", "1961-03-12", "12/03/61"])
def test_a_date_is_found_in_every_writing(text):
    item = b.item_of("r", "naissance", "1961-03-12", "12/03/1961", b.Book())
    out = copie.replaced(f"né le {text} à Lyon", b.Finder([item]))
    assert "61" not in out and out.startswith("né le ") and out.endswith(" à Lyon")


def test_a_name_in_an_address_or_in_spaced_letters_is_found():
    finder = b.Finder([b.item_of("r", "nom", "claire vernolle", "Claire Vernolle", b.Book())])
    for text in ("c.vernolle@societe.test", "cvernolle@societe.test", "V E R N O L L E", "CLAIREVERNOLLE",
                 "www.vernolle.test", "Ver-\nnolle"):
        assert finder.hits(text), text
    assert not finder.hits("une eau claire")             # a common word in lower case stays


def test_the_replacements_are_unique_and_never_a_word_of_the_document():
    book = b.Book()
    book.avoid_texts(["Paula Modèle 100001 rue 1 Exempleville"])
    names = [b.shown("nom", f"Jean Famille{chr(97 + k)}", book) for k in range(26)]
    assert len({n.split()[1] for n in names}) == 26
    assert not any("Modèle" in n for n in names)
    assert b.shown("compte", "14328", book) != "100001"


def test_a_replacement_typed_is_refused_when_real_taken_or_empty():
    book = b.Book()
    b.shown("nom", "Claire Vernolle", book), b.shown("compte", "14328", book)
    taken = b.shown("compte", "99887", book)
    for new, code in (("", "biffage_bad_replacement"), ("\u202e", "biffage_bad_replacement"),
                      ("99887", "biffage_replacement_is_real"), (taken, "biffage_replacement_taken")):
        with pytest.raises(b.DocumentError) as error:
            b.typed("compte", "14328", "14328", new, book)
        assert error.value.code == code
        assert not new.strip("\u202e") or new not in str(error.value)
    with pytest.raises(b.DocumentError) as error:
        b.typed("nom", "claire vernolle", "Claire Vernolle", "Anne Vernolle", book)
    assert error.value.code == "biffage_replacement_is_real"
    b.typed("nom", "claire vernolle", "Claire Vernolle", "Client Alpha", book)
    assert b.shown("nom", "VERNOLLE Claire", book) == "ALPHA Client"


# ---- the copy ---------------------------------------------------------------------------------

def test_nothing_is_left_of_a_document_that_holds_the_values_everywhere():
    data = pdfs.statement(everywhere=True)
    assert len(pdfs.left(data)) == len(pdfs.SECRETS)     # the control sees them in the original
    made, rows = biff(data, images=True)
    assert "leak" not in made, made
    copy = made["data"]
    assert pdfs.left(copy) == []
    seen = words(copy)
    for kept in pdfs.KEPT:
        assert kept in seen, kept
    for _found, shown in rows:
        assert "".join(shown.split()) in "".join(seen.split()) or _found.genre in ("rib", "iban"), _found.genre
    with pymupdf.open(stream=copy, filetype="pdf") as doc:
        assert not doc.embfile_count() and not doc.is_form_pdf and not any(doc.metadata.get(k) for k in (
            "title", "author", "subject", "keywords", "creator", "producer"))
        assert [level for level, _t, _p in doc.get_toc()] == [1, 2]
        assert [(link["kind"], link["page"]) for link in doc[0].get_links()] == [(pymupdf.LINK_GOTO, 1)]
        assert not list(doc[0].annots()) and doc.get_xml_metadata() == ""
        assert doc[0].get_image_info() == [] or all(i["width"] <= 1 for i in doc[0].get_image_info())
    assert copy.count(b"startxref") == 1
    assert made["report"]["as_images"] == []


def test_a_recognition_reads_no_value_on_the_copy_and_reads_the_replacements():
    made, rows = biff(pdfs.statement())
    seen = pdfs.recognised(made["data"], TESSDATA, 300)
    flat = b.folded(seen)
    for secret in ("claire", "vernolle", "lilas", "1961", "durand"):
        assert secret not in flat
    name = next(shown for f, shown in rows if f.genre == "nom")
    assert b.folded(name.split()[-1]) in flat
    assert next(shown for f, shown in rows if f.genre == "compte") in seen


@pytest.mark.parametrize("layer, turned", [(False, 0), (True, 0), (True, 90)])
def test_a_scan_loses_its_values_in_the_picture_and_in_the_hidden_layer(layer, turned):
    data = pdfs.scanned(pdfs.statement(), layer=layer, turned=turned)
    if turned:                                           # scanned upside: shown upright by /Rotate
        with pymupdf.open() as doc, pymupdf.open(stream=pdfs.scanned(pdfs.statement(), layer=False)) as flat:
            for page in flat:
                pix = page.get_pixmap(matrix=pymupdf.Matrix(200 / 72, 200 / 72).prerotate(-90))
                sheet = doc.new_page(width=page.rect.height, height=page.rect.width)
                sheet.insert_image(sheet.rect, stream=pix.tobytes("jpeg"))
                sheet.insert_text((100, 100), pdfs.NAME + " 14328", render_mode=3)
                sheet.set_rotation(90)
            data = doc.tobytes()
    made, rows = biff(data)
    assert "leak" not in made, made
    assert made["report"]["as_images"] == [0, 1] and made["report"]["replaced"] >= 12
    assert pdfs.left(made["data"]) == []
    flat = b.folded(pdfs.recognised(made["data"], TESSDATA, 300))
    assert not [s for s in ("claire", "vernolle", "14328,00", "lilas", "durand") if s in flat]
    assert "fr0010315770" in flat and "125,4567" in flat
    assert "FR0010315770" in words(made["data"])         # the copy stays searchable


def test_a_turned_and_cropped_page_of_text():
    with pymupdf.open(stream=pdfs.statement(), filetype="pdf") as doc:
        doc[0].set_rotation(90)
        doc[1].set_cropbox(pymupdf.Rect(20, 20, 500, 200))    # its table of the RIB is cut, still in the file
        data = doc.tobytes()
    made, _rows = biff(data)
    assert "leak" not in made, made
    assert pdfs.left(made["data"]) == []
    assert "30004" not in pdfs.everything(made["data"])
    with pymupdf.open(stream=made["data"], filetype="pdf") as doc:
        assert (round(doc[0].rect.width), round(doc[0].rect.height)) == (842, 595)
        assert (round(doc[1].rect.width), round(doc[1].rect.height)) == (480, 180)


def test_the_share_of_a_table_keeps_the_number_that_looks_like_the_account():
    made, _rows = biff(pdfs.statement())
    line = next(t for t in words(made["data"]).splitlines() if "Fonds Europe" in t)
    assert re.search(r"\b14328\b", line) and "14 328,00" in line


def test_the_amounts_go_only_when_they_are_ticked():
    kept, _ = biff(pdfs.statement())
    gone, _ = biff(pdfs.statement(), amounts=True)
    assert "1 250,75" in words(kept["data"]) and "1 250,75" not in words(gone["data"])
    assert "125,4567" in words(gone["data"]) and "45 %" in words(gone["data"])


def test_the_zones_to_blacken_of_the_document_are_applied():
    with pymupdf.open(stream=pdfs.statement(), filetype="pdf") as doc:
        doc[0].add_redact_annot(pymupdf.Rect(38, 306, 160, 318))
        data = doc.tobytes()
    made, _rows = biff(data)
    assert "Fonds Monde" not in words(made["data"]) and made["report"]["marks"] == 1
    with pymupdf.open(stream=made["data"], filetype="pdf") as doc:
        assert doc[0].get_pixmap().pixel(100, 312) == (0, 0, 0)


# ---- where MuPDF does not look ----------------------------------------------------------------

def _hidden_layer(doc):
    ocg = doc.add_ocg("Client Vernolle", on=False)
    doc[0].insert_text((40, 600), "Dossier de Claire Vernolle", oc=ocg)


def _pattern(doc):
    page = doc[0]
    xref = doc.get_new_xref()
    doc.update_object(xref, "<</Type/Pattern/PatternType 1/PaintType 1/TilingType 1/BBox[0 0 300 40]/XStep 300/YStep 40"
                            "/Resources<</Font<</F<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    doc.update_stream(xref, b"BT /F 12 Tf 5 10 Td (Claire Vernolle) Tj ET")
    holder = int(doc.xref_get_key(page.xref, "Resources")[1].split()[0])
    doc.xref_set_key(holder, "Pattern", f"<</P1 {xref} 0 R>>")
    content = page.get_contents()[0]
    doc.update_stream(content, doc.xref_stream(content) + b"\nq /Pattern cs /P1 scn 40 100 300 40 re f Q\n")


def _under_a_picture(doc):
    doc[0].insert_text((40, 600), "Claire Vernolle, compte 14328")
    doc[0].draw_rect(pymupdf.Rect(30, 585, 300, 610), fill=(1, 1, 1), color=None)


def _photo(doc):
    """A photo whose Exif, comment and tail say the name, and one of a letter with the name on it."""
    jpeg = pymupdf.Pixmap(pdfs.logo()).tobytes("jpeg")
    note = b"Claire VERNOLLE 14328"
    jpeg = jpeg[:2] + b"\xff\xe1" + (len(note) + 8).to_bytes(2, "big") + b"Exif\0\0" + note + b"\xff\xfe" \
        + (len(note) + 2).to_bytes(2, "big") + note + jpeg[2:] + note
    doc[0].insert_image((300, 500, 420, 540), stream=jpeg)


def _picture_of_text(doc):
    doc[0].insert_image((40, 600, 220, 660), stream=pdfs.logo("VERNOLLE"))


def _cropped_picture(doc):
    with pymupdf.open() as other:
        page = other.new_page(width=600, height=60)
        page.insert_text((20, 40), "Fonds Monde", fontsize=20)
        page.insert_text((400, 40), "VERNOLLE", fontsize=20)
        png = page.get_pixmap(dpi=150).tobytes("png")
    doc[0].insert_image((300, 700, 900, 760), stream=png)


def _soft_hyphens(doc):
    doc[0].insert_htmlbox((40, 600, 400, 640), "<p>Dossier Ver\u00adnolle, Cla\u200bire</p>")


@pytest.mark.parametrize("lay", [_hidden_layer, _pattern, _under_a_picture, _photo, _picture_of_text, _cropped_picture,
                                 _soft_hyphens])
def test_a_value_hidden_in_a_corner_of_the_page(lay):
    with pymupdf.open(stream=pdfs.statement(), filetype="pdf") as doc:
        lay(doc)
        doc.select([0])
        data = doc.tobytes()
    made, _rows = biff(data)
    assert "leak" not in made, made
    assert pdfs.left(made["data"]) == []
    with pymupdf.open(stream=made["data"], filetype="pdf") as doc:
        for page in doc:
            for image in page.get_images():              # each picture of the copy, whole
                raw = doc.xref_stream_raw(image[0])
                assert b"VERNOLLE" not in raw and b"Vernolle" not in raw
                pix = pymupdf.Pixmap(doc, image[0])
                if pix.width < 60:
                    continue
                if pix.colorspace is None or pix.colorspace.n != 3 or pix.alpha:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(pix, 0) if pix.alpha else pix)
                seen = copie.read_words(pix, pix.width * 0.24, pix.height * 0.24, TESSDATA, 300)
                assert "vernolle" not in b.folded(" ".join(w[1] for w in seen))


# ---- the reading again ------------------------------------------------------------------------

def test_a_page_not_cleaned_is_written_again_as_a_picture(monkeypatch):
    """Negative control: the redaction does nothing, the reading of the text finds the values."""
    monkeypatch.setattr(copie, "text_page", lambda one, *_a: pymupdf.open(stream=one.tobytes(), filetype="pdf"))
    made, _rows = biff(pdfs.statement())
    assert made["report"]["as_images"] == [0, 1] and pdfs.left(made["data"]) == []


def test_a_copy_that_still_holds_a_value_is_refused(monkeypatch):
    """Negative control: neither way of writing cleans; no copy comes out, and the refusal says no
    value."""
    def same(one, *_a):
        return pymupdf.open(stream=getattr(one, "parent", one).tobytes(), filetype="pdf")

    monkeypatch.setattr(copie, "text_page", same)
    monkeypatch.setattr(copie, "image_page", same)
    made, _rows = biff(pdfs.statement())
    assert set(made) == {"leak"} and made["leak"]["page"] == 0
    assert "ernolle" not in repr(made).lower() and "14328" not in repr(made)


def test_a_value_only_drawn_is_seen_by_the_recognition(monkeypatch):
    """Negative control: the page becomes its picture without anything painted over."""
    def picture(one, *_a):
        one = one if isinstance(one, pymupdf.Page) else one[0]
        out = pymupdf.open()
        page = out.new_page(width=one.rect.width, height=one.rect.height)
        page.insert_image(page.rect, pixmap=one.get_pixmap(dpi=200))
        return out

    monkeypatch.setattr(copie, "text_page", picture)
    monkeypatch.setattr(copie, "image_page", picture)
    made, _rows = biff(pdfs.statement())
    assert made["leak"]["where"] == "recognition"


@pytest.mark.parametrize("change, where", [
    (lambda doc: doc.set_metadata({"title": "x"}), "info"),
    (lambda doc: doc.embfile_add("a", b"b"), "catalog"),
    (lambda doc: doc[0].add_text_annot((10, 10), "x"), "annotation"),
    (lambda doc: doc[0].insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(1, 1, 9, 9), "uri": "http://a.test"}),
     "link"),
    (lambda doc: doc.xref_set_key(doc[0].xref, "PieceInfo", "<</A 1>>"), "page"),
])
def test_the_parts_of_the_copy_are_only_pages(change, where):
    made, _rows = biff(pdfs.statement())
    with pymupdf.open(stream=made["data"], filetype="pdf") as doc:
        assert copie._parts(doc, made["data"]) is None
        change(doc)
        data = doc.tobytes()
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        assert copie._parts(doc, data) == where


def test_an_earlier_version_of_the_file_is_not_a_copy(tmp_path):
    made, _rows = biff(pdfs.statement())
    path = tmp_path / "a.pdf"
    path.write_bytes(made["data"])
    with pymupdf.open(path) as doc:
        doc[0].set_rotation(90)
        doc.saveIncr()
    data = path.read_bytes()
    with pymupdf.open(stream=io.BytesIO(data), filetype="pdf") as doc:
        assert copie._parts(doc, data) == "revision"
