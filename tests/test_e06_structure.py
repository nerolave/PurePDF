"""Step 06, engine and API of the structure panel: points 1 and 3 to 18, 25 of the recipe.

Every measure is the one of the recipe, recounted here by PyMuPDF on the same PDF.
This file is the negative control of the step: without ``app/engine/structure.py``
and ``app/routes/structure.py`` it fails at import, it never skips.
"""

from __future__ import annotations

import inspect
import json
import logging
import os
import re

import httpx
import numpy as np
import pymupdf
import pytest

from app.engine import document, structure, textedit
from app.routes import structure as structure_routes
from fixtures import e06_pdfs

FIELDS = structure.FIELDS
NEW = {
    "title": "Rapport révisé",
    "author": "Paul Durand",
    "subject": "Nouveau sujet",
    "keywords": "révision, 2026",
    "creator": "Éditeur PDF",
    "producer": "Producteur neuf",
}


def rev() -> int:
    return document.info()["revision"]


def open_case(name: str, password: str | None = None) -> dict:
    return document.open_bytes(e06_pdfs.CASES[name](), name=f"{name}.pdf", password=password,
                               discard=True)


def open_file(tmp_path, name: str, password: str | None = None, file: str | None = None) -> str:
    path = tmp_path / (file or f"{name}.pdf")
    path.write_bytes(e06_pdfs.CASES[name]())
    document.open_path(str(path), password=password, discard=True)
    return str(path)


def refused(code: str, fn, *args):
    with pytest.raises(document.DocumentError) as err:
        fn(*args)
    assert err.value.code == code, (err.value.code, err.value.detail)
    return err.value


def page_texts(doc: pymupdf.Document) -> list[str]:
    return [p.get_text() for p in doc]


def snapshot() -> bytes:
    with document.locked() as doc:
        return doc.tobytes(no_new_id=True)


# ---- point 1: the PDF of the tests ------------------------------------------------------

def test_full_pdf_carries_every_element():
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    assert doc.page_count == 3
    for key in FIELDS + ("creationDate", "modDate"):
        assert doc.metadata[key] == e06_pdfs.METADATA[key], key
    xmp = doc.get_xml_metadata()
    assert "Rapport annuel" in xmp and "Claire Martin" in xmp and "<pdfaid:part>2</pdfaid:part>" in xmp
    toc = doc.get_toc(simple=False)
    assert {e[0] for e in toc} == {1, 2, 3}
    assert any(e[2] == 3 for e in toc)
    assert any(e[3].get("kind") == pymupdf.LINK_URI for e in toc)
    fonts = {f[0]: f for p in doc for f in p.get_fonts(full=True)}.values()
    kinds = {(f[2], f[1] != "n/a", bool(re.match(r"[A-Z]{6}\+", f[3]))) for f in fonts}
    assert ("TrueType", True, True) in kinds  # TrueType, embedded, partial
    assert ("Type1", False, False) in kinds  # Base 14, not embedded
    assert any(k[0] == "Type0" for k in kinds)
    draws = [i[0] for p in doc for i in p.get_images(full=True)]
    assert len(set(draws)) == 2 and len(draws) == 3  # one image drawn twice
    assert len({a.type[1] for p in doc for a in p.annots()}) == 2
    assert sum(1 for p in doc for _w in p.widgets()) == 1
    assert doc.embfile_names() == ["annexe.txt"]


def test_other_pdfs_of_point_1():
    red = pymupdf.open("pdf", e06_pdfs.redactions_pdf())
    pending = [len(list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT]))) for p in red]
    assert pending == [1, 1, 0]
    first = red[0]
    assert first.get_text(clip=first.first_annot.rect).strip() == e06_pdfs.SECRET_WORD
    assert red[1].get_images()  # the second zone lies on an image
    d = pymupdf.open("pdf", e06_pdfs.encrypted_distinct_pdf())
    assert d.authenticate(e06_pdfs.USER_PASSWORD) == 2
    assert "256-bit AES" in d.metadata["encryption"]
    assert pymupdf.open("pdf", e06_pdfs.encrypted_distinct_pdf()).authenticate(
        e06_pdfs.OWNER_PASSWORD) == 4
    assert pymupdf.open("pdf", e06_pdfs.encrypted_same_pdf()).authenticate(e06_pdfs.SAME_PASSWORD) == 6
    r = pymupdf.open("pdf", e06_pdfs.restricted_pdf())
    assert not r.needs_pass and r.metadata["encryption"]
    b = pymupdf.open("pdf", e06_pdfs.bare_pdf())
    assert not any(b.metadata[k] for k in FIELDS) and b.get_toc() == []


# ---- points 3 to 5: metadata --------------------------------------------------------------

def test_describe_shows_the_six_fields_and_the_dates():
    open_case("full")
    d = structure.describe()
    assert d["revision"] == rev()
    assert d["metadata"] == {k: e06_pdfs.METADATA[k] for k in FIELDS}
    assert d["dates"] == {"created": "2025-03-14T09:30:00+01:00", "modified": "2025-04-02T18:15:00+02:00"}


def test_set_metadata_undo_redo_and_modified():
    open_case("full")
    info = structure.set_metadata(NEW, rev())
    assert info["modified"] and info["undo_label"] == "Modification des métadonnées"
    with document.locked() as doc:
        assert {k: doc.metadata[k] for k in FIELDS} == NEW
        assert doc.metadata["creationDate"] == e06_pdfs.METADATA["creationDate"]
    document.undo()
    with document.locked() as doc:
        assert {k: doc.metadata[k] for k in FIELDS} == {k: e06_pdfs.METADATA[k] for k in FIELDS}
    assert not document.info()["modified"]
    document.redo()
    with document.locked() as doc:
        assert {k: doc.metadata[k] for k in FIELDS} == NEW


def test_emptied_field_removes_the_information():
    open_case("full")
    structure.set_metadata({**NEW, "author": "", "keywords": ""}, rev())
    with document.locked() as doc:
        info = doc.xref_get_key(-1, "Info")[1]
        xref = int(info.split()[0])
        assert doc.xref_get_key(xref, "Author")[0] == "null"
        assert doc.xref_get_key(xref, "Keywords")[0] == "null"
        assert doc.metadata["author"] == "" and doc.metadata["title"] == NEW["title"]
        xmp = doc.get_xml_metadata()
    assert "dc:creator" not in xmp and "Keywords" not in xmp


@pytest.mark.parametrize("value,code", [
    ("x" * 1001, "structure_field_too_long"),
    ("ligne\nautre", "structure_control_char"),
    ("tab\there", "structure_control_char"),
    ("nul\x00", "structure_control_char"),
    ("del\x7f", "structure_control_char"),
])
def test_bad_field_refused_without_effect(value, code):
    open_case("full")
    before, r = snapshot(), rev()
    refused(code, structure.set_metadata, {**NEW, "subject": value}, r)
    assert snapshot() == before and rev() == r and not document.info()["modified"]


def test_field_of_1000_characters_accepted():
    open_case("full")
    structure.set_metadata({**NEW, "subject": "é" * 1000}, rev())
    with document.locked() as doc:
        assert doc.metadata["subject"] == "é" * 1000


@pytest.mark.parametrize("values", [None, [], {"title": "x"}, {**NEW, "extra": "x"},
                                    {**NEW, "title": 3}])
def test_malformed_metadata_refused(values):
    open_case("full")
    refused("structure_bad_request", structure.set_metadata, values, rev())


def test_xmp_gets_the_values_and_keeps_the_rest():
    open_case("full")
    structure.set_metadata(NEW, rev())
    with document.locked() as doc:
        xmp = doc.get_xml_metadata()
    for value in NEW.values():
        assert value in xmp, value
    assert "Rapport annuel" not in xmp and "Claire Martin" not in xmp
    assert "<pdfaid:part>2</pdfaid:part>" in xmp and "<pdfaid:conformance>B</pdfaid:conformance>" in xmp
    assert xmp.startswith('<?xpacket begin=') and xmp.rstrip().endswith('<?xpacket end="w"?>')
    assert re.search(r"<dc:title><rdf:Alt><rdf:li xml:lang=\"x-default\">Rapport révisé</rdf:li>", xmp)
    assert re.search(r"<dc:creator><rdf:Seq><rdf:li>Paul Durand</rdf:li>", xmp)
    assert "<dc:description><rdf:Alt><rdf:li xml:lang=\"x-default\">Nouveau sujet" in xmp
    assert "<pdf:Keywords>révision, 2026</pdf:Keywords>" in xmp
    assert "<xmp:CreatorTool>Éditeur PDF</xmp:CreatorTool>" in xmp
    assert "<pdf:Producer>Producteur neuf</pdf:Producer>" in xmp


def _open_with(info: dict) -> dict:
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    doc.set_metadata({**doc.metadata, **info})
    document.open_bytes(doc.tobytes(), name="rule.pdf", discard=True)
    with document.locked() as d:
        return {k: d.metadata[k] or "" for k in FIELDS}


def _xmp() -> str:
    with document.locked() as d:
        return d.get_xml_metadata()


# The rule of set_metadata, one test per branch (B02, B05, B06, B07).

def test_rule_changed_field_written_in_info_and_xmp():
    values = _open_with({})
    structure.set_metadata({**values, "title": "Titre neuf"}, rev())
    with document.locked() as d:
        assert d.metadata["title"] == "Titre neuf"
    assert "Titre neuf" in _xmp() and "Rapport annuel" not in _xmp()


def test_rule_emptied_field_removed_from_info_and_xmp():
    values = _open_with({})
    assert "Claire Martin" in _xmp()
    structure.set_metadata({**values, "author": ""}, rev())
    with document.locked() as d:
        assert d.metadata["author"] == ""
    assert "Claire Martin" not in _xmp() and "dc:creator" not in _xmp()


def test_rule_untouched_empty_field_keeps_its_xmp_place():
    # B07: Info author empty, XMP author filled; only the subject changes.
    values = _open_with({"author": ""})
    assert values["author"] == "" and "Claire Martin" in _xmp()
    structure.set_metadata({**values, "subject": "Sujet neuf"}, rev())
    with document.locked() as d:
        assert d.metadata["author"] == ""
    assert "Claire Martin" in _xmp() and "Sujet neuf" in _xmp()


def test_rule_untouched_value_filtered_for_xml():
    # B06: untouched Info values with characters XML 1.0 cannot hold; one made of
    # them only leaves its XMP place as it is.
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    info = int(doc.xref_get_key(-1, "Info")[1].split()[0])
    doc.xref_set_key(info, "Title", "(A\\001B)")
    doc.xref_set_key(info, "Author", "(\\001)")
    document.open_bytes(doc.tobytes(), name="rule.pdf", discard=True)
    with document.locked() as d:
        values = {k: d.metadata[k] or "" for k in FIELDS}
    assert values["title"] == "A" + chr(1) + "B" and values["author"] == chr(1)
    structure.set_metadata({**values, "subject": "Sujet neuf"}, rev())
    xmp = _xmp()
    assert chr(1) not in xmp and "AB" in xmp and "Claire Martin" in xmp
    with document.locked() as d:
        assert d.metadata["title"] == "A" + chr(1) + "B" and d.metadata["author"] == chr(1)


def test_rule_untouched_filled_field_goes_to_xmp_not_rewritten_in_info():
    # B05: Info and XMP disagree on the title; only the subject changes.
    values = _open_with({"title": "Titre à jour"})
    assert "Rapport annuel" in _xmp()
    structure.set_metadata({**values, "subject": "Sujet neuf"}, rev())
    xmp = _xmp()
    assert "Rapport annuel" not in xmp and "Titre à jour" in xmp and "Sujet neuf" in xmp
    assert "<pdfaid:part>2</pdfaid:part>" in xmp
    # Nothing left to change in Info nor XMP: no operation.
    r = rev()
    with document.locked() as d:
        values = {k: d.metadata[k] or "" for k in FIELDS}
    assert structure.set_metadata(values, r)["revision"] == r


def test_b05_only_the_xmp_diverges_is_still_written():
    # No field differs from Info, but XMP holds an old title: applying writes it.
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    doc.set_metadata({**doc.metadata, "title": "Titre à jour"})
    document.open_bytes(doc.tobytes(), name="b05.pdf", discard=True)
    with document.locked() as d:
        values = {k: d.metadata[k] or "" for k in FIELDS}
    r = rev()
    info = structure.set_metadata(values, r)
    assert info["revision"] != r and info["undo_label"] == "Modification des métadonnées"
    with document.locked() as d:
        xmp = d.get_xml_metadata()
    assert "Rapport annuel" not in xmp and "Titre à jour" in xmp


def test_no_xmp_stream_is_created():
    open_case("bare")
    assert structure.describe()["xmp"] is False
    structure.set_metadata(NEW, rev())
    with document.locked() as doc:
        assert doc.xref_xml_metadata() == 0
        assert doc.metadata["title"] == NEW["title"]


def test_unreadable_xmp_refused_without_effect():
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    doc.set_xml_metadata("<x:xmpmeta><broken")
    document.open_bytes(doc.tobytes(), name="b.pdf")
    before = snapshot()
    refused("structure_xmp_unreadable", structure.set_metadata, NEW, rev())
    assert snapshot() == before


def test_save_as_then_reopen_keeps_the_values(tmp_path, monkeypatch):
    # The fake extension of conftest leaves its before_save hook registered once loaded.
    monkeypatch.setattr(document, "_hooks", [])
    open_case("full")
    structure.set_metadata(NEW, rev())
    target = tmp_path / "out.pdf"
    document.save(str(target))
    doc = pymupdf.open(str(target))
    assert {k: doc.metadata[k] for k in FIELDS} == NEW
    xmp = doc.get_xml_metadata()
    assert all(v in xmp for v in NEW.values()) and "Rapport annuel" not in xmp
    assert "<pdfaid:part>2</pdfaid:part>" in xmp


# ---- points 6 to 8: bookmarks, fonts, objects --------------------------------------------

def test_bookmarks():
    open_case("full")
    assert structure.describe()["bookmarks"] == [
        {"level": 1, "title": "Introduction", "page": 1, "uri": None},
        {"level": 2, "title": "Contexte", "page": 2, "uri": None},
        {"level": 3, "title": "Détail du contexte", "page": 3, "uri": None},
        {"level": 1, "title": "Site de l'éditeur", "page": None, "uri": "https://example.com/rapport"},
    ]
    open_case("bare")
    assert structure.describe()["bookmarks"] == []


def test_fonts_equal_get_fonts():
    open_case("full")
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    expected = {}
    for page in doc:
        for xref, ext, kind, base, *_rest in page.get_fonts(full=True):
            e = expected.setdefault(xref, {"xref": xref, "name": re.sub(r"^[A-Z]{6}\+", "", base),
                                           "type": kind, "pages": []})
            e["embedding"] = ("none" if ext == "n/a" else "partial" if re.match(r"[A-Z]{6}\+", base)
                              else "embedded")
            if page.number + 1 not in e["pages"]:
                e["pages"].append(page.number + 1)
    fonts = structure.describe()["fonts"]
    assert sorted(fonts, key=lambda f: f["xref"]) == sorted(expected.values(), key=lambda f: f["xref"])
    assert len(fonts) == len({f["xref"] for f in fonts})  # once per object
    assert not any("+" in f["name"] for f in fonts)
    assert {f["embedding"] for f in fonts} == {"partial", "none"}
    helv = next(f for f in fonts if f["name"] == "Helvetica")
    assert helv["pages"] == [2, 3]


def test_objects_recounted():
    open_case("full")
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    annots = {}
    for p in doc:
        for a in p.annots():
            annots[a.type[1]] = annots.get(a.type[1], 0) + 1
    assert structure.describe()["objects"] == {
        "version": doc.metadata["format"],
        "object_count": doc.xref_length() - 1,
        "page_count": doc.page_count,
        "image_count": len({i[0] for p in doc for i in p.get_images(full=True)}),
        "annotations": annots,
        "form_fields": sum(1 for p in doc for _w in p.widgets()),
        "attachments": doc.embfile_names(),
        "encryption": None,
        "signed": False,
    }
    assert annots == {"Square": 1, "Text": 2}


def test_objects_encryption_and_signature():
    open_case("encrypted_same", e06_pdfs.SAME_PASSWORD)
    assert structure.describe()["objects"]["encryption"] == "AES 256 bits"
    open_case("signed")
    assert structure.describe()["objects"]["signed"] is True


# ---- points 9 to 11: pending redactions --------------------------------------------------

def zone_pixels(page: pymupdf.Page, rect: pymupdf.Rect) -> np.ndarray:
    pix = page.get_pixmap(clip=rect, annots=False, colorspace=pymupdf.csRGB, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)


def words(page: pymupdf.Page) -> list:
    return [(w[4], tuple(round(v, 2) for v in w[:4])) for w in page.get_text("words")]


def test_redactions_listed():
    open_case("redactions")
    pending = structure.describe()["redactions"]
    assert [p["page"] for p in pending] == [0, 1]
    assert [len(p["rects"]) for p in pending] == [1, 1]
    assert pymupdf.Rect(pending[1]["rects"][0]) == e06_pdfs.IMAGE_ZONE
    open_case("full")
    assert structure.describe()["redactions"] == []


def test_apply_one_page_then_undo_redo():
    open_case("redactions")
    with document.locked() as doc:
        first = doc[0]
        zone = pymupdf.Rect(first.first_annot.rect)
        kept = [w for w in words(doc[0]) if w[0] != e06_pdfs.SECRET_WORD]
        texts = page_texts(doc)
    info = structure.apply_redactions(0, rev())
    assert info["undo_label"] and info["modified"]
    with document.locked() as doc:
        assert e06_pdfs.SECRET_WORD not in doc[0].get_text(clip=zone)
        assert e06_pdfs.SECRET_WORD not in doc[0].get_text()
        assert words(doc[0]) == kept  # neighbours keep their text and rectangle
        assert not list(doc[0].annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        assert len(list(doc[1].annots(types=[pymupdf.PDF_ANNOT_REDACT]))) == 1
    document.undo()
    with document.locked() as doc:
        assert page_texts(doc) == texts
        assert len(list(doc[0].annots(types=[pymupdf.PDF_ANNOT_REDACT]))) == 1
    document.redo()
    with document.locked() as doc:
        assert e06_pdfs.SECRET_WORD not in doc[0].get_text()
        assert not list(doc[0].annots(types=[pymupdf.PDF_ANNOT_REDACT]))


def test_apply_all_erases_the_image_pixels_only_under_the_zone():
    open_case("redactions")
    zone = e06_pdfs.IMAGE_ZONE
    outside = pymupdf.Rect(e06_pdfs.IMAGE_RECT.x0, e06_pdfs.IMAGE_RECT.y0,
                           e06_pdfs.IMAGE_RECT.x1, zone.y0 - 2)
    with document.locked() as doc:
        under_before = zone_pixels(doc[1], zone + (2, 2, -2, -2))
        out_before = zone_pixels(doc[1], outside)
        under_words = words(doc[1])
    assert under_before.std() > 10  # the image is not uniform there
    structure.apply_redactions(None, rev())
    with document.locked() as doc:
        under = zone_pixels(doc[1], zone + (2, 2, -2, -2))
        assert under.std() < 1 and not np.array_equal(under, under_before)
        assert np.array_equal(zone_pixels(doc[1], outside), out_before)
        assert words(doc[1]) == under_words
        assert not any(list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT])) for p in doc)


def test_remove_keeps_the_content_and_undo_gives_them_back():
    open_case("redactions")
    with document.locked() as doc:
        texts = page_texts(doc)
        images = [doc.xref_stream_raw(i[0]) for i in doc[1].get_images()]
    info = structure.remove_redactions(0, rev())
    assert info["undo_label"]
    with document.locked() as doc:
        assert page_texts(doc) == texts
        assert not list(doc[0].annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        assert len(list(doc[1].annots(types=[pymupdf.PDF_ANNOT_REDACT]))) == 1
    structure.remove_redactions(None, rev())
    with document.locked() as doc:
        assert page_texts(doc) == texts
        assert [doc.xref_stream_raw(i[0]) for i in doc[1].get_images()] == images
        assert not any(list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT])) for p in doc)
    document.undo()
    document.undo()
    with document.locked() as doc:
        assert [len(list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT]))) for p in doc] == [1, 1, 0]


@pytest.mark.parametrize("action", ["apply", "remove"])
def test_textedit_accepts_the_page_again(action):
    open_case("redactions")
    with document.locked() as doc:
        r = next(pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == "visible")
    point = [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]]
    refused("textedit_pending_redaction", textedit.replace, 0, point, "lisible", rev())
    fn = structure.apply_redactions if action == "apply" else structure.remove_redactions
    fn(None, rev())
    textedit.replace(0, point, "lisible", rev())
    with document.locked() as doc:
        assert "lisible" in doc[0].get_text().split()


def test_redactions_refusals():
    open_case("redactions")
    before = snapshot()
    refused("structure_no_redaction", structure.apply_redactions, 2, rev())
    refused("structure_no_such_page", structure.remove_redactions, 3, rev())
    refused("structure_bad_request", structure.apply_redactions, "0", rev())
    refused("structure_stale", structure.apply_redactions, 0, rev() - 1)
    assert snapshot() == before


GRID_CROP = pymupdf.Rect(40, 50, 500, 700)


def _turned_page_pdf(rotation: int, cropped: bool, quads: bool = False) -> bytes:
    """A link, a note and a field over the word SECRET, the same three over LIBRE, a
    pending Redact over SECRET and its two neighbours; then cropped (CropBox off the
    MediaBox origin) and turned, the order of the panel (zone marked, page turned).
    ``quads``: the Redact marks its zone by /QuadPoints (as Acrobat writes them), the
    zone over SECRET and a second one over an empty part of the page."""
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.insert_text((72, 100), "SECRET mot", fontsize=12, fontname="helv")
    p.insert_text((72, 400), "LIBRE autre", fontsize=12, fontname="helv")
    found = {w[4]: pymupdf.Rect(w[:4]) for w in p.get_text("words")}
    for word in ("SECRET", "LIBRE"):
        r = found[word]
        p.insert_link({"kind": pymupdf.LINK_URI, "from": r, "uri": f"https://{word}.invalid"})
        p.add_text_annot((r.x1 + 2, r.y0), f"note {word}")
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = f"field {word}"
        w.field_value = word
        w.rect = pymupdf.Rect(r.x1 + 30, r.y0, r.x1 + 130, r.y1)
        p.add_widget(w)
    s = found["SECRET"]
    zone = pymupdf.Rect(s.x0 - 2, s.y0 - 2, s.x1 + 140, s.y1 + 2)
    if cropped:
        p.set_cropbox(GRID_CROP)
        zone = zone - (GRID_CROP.x0, GRID_CROP.y0, GRID_CROP.x0, GRID_CROP.y0)
    annot = p.add_redact_annot(zone)
    if quads:
        x0, y0, x1, y1 = (float(v) for v in doc.xref_get_key(annot.xref, "Rect")[1].strip("[]").split())
        empty = (x0, y0 - 200, x1, y1 - 200)
        numbers = [c for a, b, c2, d in ((x0, y0, x1, y1), empty)
                   for c in (a, d, c2, d, a, b, c2, b)]
        doc.xref_set_key(annot.xref, "QuadPoints", "[" + " ".join(f"{n:g}" for n in numbers) + "]")
        doc.xref_set_key(annot.xref, "Rect", f"[{x0:g} {y0 - 200:g} {x1:g} {y1:g}]")
    p.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data


def _page_objects(doc: pymupdf.Document) -> dict:
    p = doc[0]
    return {
        "links": sorted(doc.xref_get_key(x, "A/URI")[1] for x, k, _i in p.annot_xrefs()
                        if k == pymupdf.PDF_ANNOT_LINK),
        "notes": sorted(a.info.get("content", "") for a in p.annots(types=[pymupdf.PDF_ANNOT_TEXT])),
        "fields": sorted(w.field_name for w in p.widgets()),
    }


@pytest.mark.parametrize("quads", [False, True], ids=["rect", "quadpoints"])
@pytest.mark.parametrize("cropped", [False, True], ids=["mediabox", "cropbox-offset"])
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_b15_zone_and_objects_compared_in_one_space(rotation, cropped, quads):
    # B15: the /Rect of each object was mapped by page.transformation_matrix, which on a
    # turned page ignores the CropBox offset; the zone and the rectangles must be compared
    # in one space whatever the rotation and the crop.
    data = _turned_page_pdf(rotation, cropped, quads)
    with pymupdf.open("pdf", data) as doc:
        assert (doc[0].rotation, doc[0].cropbox.x0 > 0) == (rotation, cropped)
        first = doc[0]
        redact = next(first.annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        assert len(redact.vertices or []) == (8 if quads else 0)
        assert _page_objects(doc) == {
            "links": ["https://LIBRE.invalid", "https://SECRET.invalid"],
            "notes": ["note LIBRE", "note SECRET"], "fields": ["field LIBRE", "field SECRET"]}
        assert "SECRET" in doc[0].get_text()
    document.open_bytes(data, name="turned.pdf", discard=True)
    structure.apply_redactions(None, rev())
    with document.locked() as doc:
        assert _page_objects(doc) == {"links": ["https://LIBRE.invalid"],
                                      "notes": ["note LIBRE"], "fields": ["field LIBRE"]}
        assert "SECRET" not in doc[0].get_text() and "LIBRE" in doc[0].get_text()


# ---- points 12 to 17: protection ----------------------------------------------------------

def no_password_in(obj, *passwords):
    text = json.dumps(obj, ensure_ascii=False)
    for pw in passwords:
        assert pw not in text


def test_protection_states(tmp_path):
    P = e06_pdfs
    open_case("plain")
    assert structure.protection()["protected"] is False
    open_file(tmp_path, "encrypted_distinct", P.USER_PASSWORD)
    p = structure.protection()
    assert (p["protected"], p["method"], p["user_password_known"], p["owner_password_known"],
            p["owner_opened"]) == (True, "AES 256 bits", True, False, False)
    open_file(tmp_path, "encrypted_distinct", P.OWNER_PASSWORD, file="o.pdf")
    p = structure.protection()
    assert (p["user_password_known"], p["owner_password_known"], p["owner_opened"],
            p["passwords_differ"]) == (False, True, True, True)
    open_file(tmp_path, "encrypted_same", P.SAME_PASSWORD)
    p = structure.protection()
    assert (p["user_password_known"], p["owner_password_known"], p["passwords_differ"]) == (True, True, False)
    open_case("restricted")
    p = structure.protection()
    assert (p["protected"], p["restrictions_only"], p["user_password_known"],
            p["owner_password_known"]) == (True, True, False, False)
    for name, pw in (("encrypted_distinct", P.USER_PASSWORD), ("encrypted_distinct", P.OWNER_PASSWORD),
                     ("encrypted_same", P.SAME_PASSWORD)):
        open_case(name, pw)
        no_password_in([structure.describe(), structure.protection(), document.info()],
                       P.USER_PASSWORD, P.OWNER_PASSWORD, P.SAME_PASSWORD)


def test_uploaded_owner_opened_with_equal_passwords_is_known():
    """Sent without a path: the bytes opened tell the two passwords are equal (B29 of step 23,
    which replaces the prudent answer of step 06: points 12 and 17)."""
    open_case("encrypted_same", e06_pdfs.SAME_PASSWORD)
    p = structure.protection()
    assert (p["passwords_differ"], p["user_password_known"]) == (False, True)


@pytest.mark.parametrize("password,confirmation,code", [
    ("", "", "structure_bad_password"),
    ("a" * 41, "a" * 41, "structure_bad_password"),
    ("mot de passeé", "mot de passeé", "structure_bad_password"),
    ("tab\tpass", "tab\tpass", "structure_bad_password"),
    ("abcdef", "abcdeg", "structure_password_mismatch"),
    (None, None, "structure_bad_request"),
])
def test_bad_password_refused_without_writing(tmp_path, password, confirmation, code):
    path = open_file(tmp_path, "plain")
    before = os.listdir(tmp_path)
    data = open(path, "rb").read()
    refused(code, structure.protect, password, confirmation, str(tmp_path / "p.pdf"), False, rev())
    assert os.listdir(tmp_path) == before and open(path, "rb").read() == data
    assert not document.info()["encrypted"]


@pytest.mark.parametrize("password", ["a", "x" * 40, " !~Az09"])
def test_protect_writes_aes256_and_opens_it(tmp_path, password):
    open_file(tmp_path, "full")
    with document.locked() as doc:
        texts, meta = page_texts(doc), {k: doc.metadata[k] for k in FIELDS}
    target = tmp_path / "protege.pdf"
    info = structure.protect(password, password, str(target), False, rev())
    assert info["path"] == str(target) and info["encrypted"] and not info["modified"]
    with pymupdf.open(str(target)) as written:
        assert written.needs_pass and written.authenticate("wrong") == 0
        assert written.authenticate(password) == 6  # opening and owner password
        assert "256-bit AES" in written.metadata["encryption"]
        every = sum(getattr(pymupdf, n) for n in dir(pymupdf) if n.startswith("PDF_PERM_"))
        assert written.permissions & every == every  # every right
        assert page_texts(written) == texts and written.page_count == 3
        assert {k: written.metadata[k] for k in FIELDS} == meta
    assert not [f for f in os.listdir(tmp_path) if f.startswith(".~")]
    assert structure.protection()["owner_opened"] and not structure.protection()["passwords_differ"]
    # A save that follows keeps the protection.
    structure.set_metadata({**meta, "title": "Après"}, rev())
    document.save()
    with pymupdf.open(str(target)) as again:
        assert again.needs_pass and again.authenticate(password) == 6
        assert again.metadata["title"] == "Après"


def test_unprotect_writes_plain(tmp_path):
    open_file(tmp_path, "encrypted_same", e06_pdfs.SAME_PASSWORD)
    with document.locked() as doc:
        texts = page_texts(doc)
    target = tmp_path / "libre.pdf"
    # step 20 (B12): the owner password is given again
    info = structure.unprotect(str(target), False, rev(), e06_pdfs.SAME_PASSWORD)
    assert info["path"] == str(target) and not info["encrypted"]
    with pymupdf.open(str(target)) as written:
        assert not written.needs_pass and written.metadata["encryption"] is None
        assert page_texts(written) == texts
    assert structure.protection()["protected"] is False
    structure.set_metadata({**NEW}, rev())
    document.save()
    with pymupdf.open(str(target)) as again:
        assert again.metadata["encryption"] is None


def test_unprotect_owner_opened_distinct(tmp_path):
    open_file(tmp_path, "encrypted_distinct", e06_pdfs.OWNER_PASSWORD)
    structure.unprotect(str(tmp_path / "libre.pdf"), False, rev(), e06_pdfs.OWNER_PASSWORD)
    assert not pymupdf.open(str(tmp_path / "libre.pdf")).needs_pass


def test_protect_over_the_own_file(tmp_path):
    path = open_file(tmp_path, "plain")
    structure.protect("secret", "secret", path, False, rev())
    assert pymupdf.open(path).needs_pass
    assert document.info()["path"] == path


@pytest.mark.parametrize("case,password,code", [
    ("encrypted_distinct", e06_pdfs.USER_PASSWORD, "structure_not_owner"),
    ("restricted", None, "structure_restricted"),
    ("signed", None, "structure_signed"),
    ("plain", None, "structure_not_protected"),
])
def test_refusals_of_rights(tmp_path, case, password, code):
    path = open_file(tmp_path, case, password)
    data = open(path, "rb").read()
    target = str(tmp_path / "out.pdf")
    if code != "structure_not_protected":
        refused(code, structure.protect, "nouveau", "nouveau", target, False, rev())
    refused(code if code != "structure_signed" else "structure_signed",
            structure.unprotect, target, False, rev())
    assert not os.path.exists(target) and open(path, "rb").read() == data


def test_unsaved_changes_refused(tmp_path):
    open_file(tmp_path, "plain")
    structure.set_metadata(NEW, rev())
    before = snapshot()
    refused("structure_unsaved_changes", structure.protect, "abc", "abc", str(tmp_path / "x.pdf"),
            False, rev())
    assert snapshot() == before and not (tmp_path / "x.pdf").exists()


def test_stale_revision_refused(tmp_path):
    open_file(tmp_path, "plain")
    refused("structure_stale", structure.protect, "abc", "abc", str(tmp_path / "x.pdf"), False,
            rev() - 1)


def test_target_checks(tmp_path):
    path = open_file(tmp_path, "plain")
    other = tmp_path / "autre.pdf"
    other.write_bytes(b"other")
    (tmp_path / "dossier.pdf").mkdir()
    cases = [
        (str(tmp_path / "x.txt"), "structure_not_pdf_path"),
        (str(tmp_path / "dossier.pdf"), "structure_is_directory"),
        (str(tmp_path / "absent" / "x.pdf"), "structure_folder_not_found"),
        (str(other), "structure_file_exists"),
        ("", "structure_bad_request"),
    ]
    listing = sorted(os.listdir(tmp_path))
    for target, code in cases:
        e = refused(code, structure.protect, "abc", "abc", target, False, rev())
        assert "abc" not in e.detail
    assert sorted(os.listdir(tmp_path)) == listing and other.read_bytes() == b"other"
    assert document.info()["path"] == path
    structure.protect("abc", "abc", str(other), True, rev())
    assert pymupdf.open(str(other)).needs_pass


def test_failed_write_removes_the_temporary(tmp_path, monkeypatch):
    path = open_file(tmp_path, "plain")
    data = open(path, "rb").read()

    def boom(self, *a, **k):
        raise RuntimeError("disk full secret-pw")

    monkeypatch.setattr(pymupdf.Document, "save", boom)
    e = refused("structure_write_failed", structure.protect, "secret-pw", "secret-pw", path, False, rev())
    assert "secret-pw" not in e.detail
    assert os.listdir(tmp_path) == [os.path.basename(path)] and open(path, "rb").read() == data
    assert document.info()["path"] == path and not document.info()["encrypted"]


def test_b16_save_keeps_both_passwords(tmp_path):
    """Point 17, engine side, as step 16 changed it (decision of the human, 2026-11-16): opened by the
    owner password alone, "Enregistrer" keeps the two passwords as they are; the opening password is
    no longer replaced by the owner one (B15), so the page asks no confirmation."""
    path = open_file(tmp_path, "encrypted_distinct", e06_pdfs.OWNER_PASSWORD)
    assert structure.protection()["passwords_differ"]
    structure.set_metadata(NEW, rev())
    document.save()
    with pymupdf.open(path) as written:
        assert written.authenticate(e06_pdfs.USER_PASSWORD) == 2
    with pymupdf.open(path) as written:
        assert written.authenticate(e06_pdfs.OWNER_PASSWORD) == 4
    assert structure.protection()["passwords_differ"]


def test_password_never_logged(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    open_file(tmp_path, "plain")
    with pytest.raises(document.DocumentError):
        structure.protect("Zz-secret-1", "Zz-secret-2", str(tmp_path / "x.pdf"), False, rev())
    structure.protect("Zz-secret-1", "Zz-secret-1", str(tmp_path / "x.pdf"), False, rev())
    assert "Zz-secret" not in caplog.text


# ---- API (points 2, 12, 18, 25) ------------------------------------------------------------

@pytest.fixture
def api(make_server):
    server = make_server()

    def call(path, body=None, content=None, method="post"):
        headers = server.headers()
        if content is not None:
            return httpx.post(f"{server.url}{path}", content=content, timeout=60,
                              headers={**headers, "Content-Type": "application/json"})
        if method == "get":
            return httpx.get(f"{server.url}{path}", headers=headers, timeout=60)
        return httpx.post(f"{server.url}{path}", json=body, headers=headers, timeout=60)

    return call


@pytest.mark.parametrize("path", ["/api/structure/metadata", "/api/structure/redactions/apply",
                                  "/api/structure/redactions/remove", "/api/structure/protect",
                                  "/api/structure/unprotect"])
@pytest.mark.parametrize("content", [b"", b"[]", b"not json", b'"text"', b"\xff\xfe"])
def test_api_body_must_be_an_object(api, path, content):
    open_case("redactions")
    before = snapshot()
    r = api(path, content=content)
    assert r.status_code == 422 and r.json()["error"] == "structure_bad_request"
    assert snapshot() == before


def test_api_reads_and_writes(api, tmp_path):
    open_case("full")
    r = api("/api/structure", method="get")
    assert r.status_code == 200 and r.json() == json.loads(json.dumps(structure.describe()))
    r = api("/api/structure/metadata", {"metadata": NEW, "revision": rev()})
    assert r.status_code == 200 and r.json()["modified"]
    r = api("/api/structure/metadata", {"metadata": NEW, "revision": 1})
    assert r.status_code == 409 and r.json()["error"] == "structure_stale"
    r = api("/api/structure/metadata", {"metadata": {**NEW, "title": "x" * 1001}, "revision": rev()})
    assert r.status_code == 400 and r.json()["error"] == "structure_field_too_long"
    open_case("redactions")
    r = api("/api/structure/redactions/apply", {"page": None, "revision": rev()})
    assert r.status_code == 200 and structure.describe()["redactions"] == []
    path = open_file(tmp_path, "plain")
    r = api("/api/structure/protect", {"password": "Ab1", "confirmation": "Ab1",
                                       "path": path, "revision": rev()})
    assert r.status_code == 200 and r.json()["encrypted"] and "Ab1" not in r.text
    r = api("/api/structure/protection", method="get")
    assert r.status_code == 200 and r.json()["owner_opened"] and "Ab1" not in r.text
    # step 20 (B12): unprotect needs the owner password, even of a protection of the session
    r = api("/api/structure/unprotect", {"path": str(tmp_path / "autre.txt"), "revision": rev(),
                                         "current_owner_password": "Ab1"})
    assert r.status_code == 400 and r.json()["error"] == "structure_not_pdf_path"
    other = tmp_path / "autre.pdf"
    other.write_bytes(b"x")
    r = api("/api/structure/unprotect", {"path": str(other), "revision": rev(),
                                         "current_owner_password": "Ab1"})
    assert r.status_code == 409 and r.json()["error"] == "structure_file_exists"
    r = api("/api/structure/unprotect", {"path": str(other), "overwrite": True, "revision": rev(),
                                         "current_owner_password": "Ab1"})
    assert r.status_code == 200 and not r.json()["encrypted"]


def test_api_without_document(api):
    for path in ("/api/structure", "/api/structure/protection"):
        r = api(path, method="get")
        assert r.status_code == 409 and r.json()["error"] == "no_document"


def test_api_textedit_replace_refuses_a_scan_word(api):
    """Point 18: the route of step 04, called directly on a word of an invisible layer."""
    open_case("scan_layer")
    with document.locked() as doc:
        r = next(pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == e06_pdfs.SCAN_WORD)
        texts = page_texts(doc)
    before, revision = snapshot(), rev()
    point = [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]]
    resp = api("/api/textedit/replace", {"page": 0, "points": point, "text": "Facture",
                                         "revision": revision})
    assert resp.status_code == 409 and resp.json()["error"] == "textedit_scan_word"
    assert rev() == revision and snapshot() == before
    with document.locked() as doc:
        assert page_texts(doc) == texts
    # The visible line of the same page stays with step 04.
    with document.locked() as doc:
        r = next(pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == "logiciel")
    resp = api("/api/textedit/replace", {"page": 0, "points": [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]],
                                         "text": "programme", "revision": revision})
    assert resp.status_code == 200, resp.text


def test_engine_has_no_interface_and_reads_under_the_lock():
    source = inspect.getsource(structure)
    code = source.replace(structure.__doc__, "")
    imports = " ".join(re.findall(r"^\s*(?:from|import) (\S+)", code, flags=re.M))
    for banned in ("fastapi", "webview", "socket", "urllib", "http", "starlette", "subprocess"):
        assert banned not in imports, banned
    assert "document.locked()" in code
    assert "document._s.encryption =" not in code and "_s.encryption[" not in code.replace(
        "enc[", "")
    assert structure_routes.router.prefix == "/api/structure"
