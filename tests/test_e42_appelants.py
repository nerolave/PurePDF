"""Step 42, phase C: the operations that declare their pages (recette 42, point 3).

For each operation that declares its pages, after it: the image of every other page is, byte for
byte, a fresh rendering of that page, and its revision did not change; the page touched has a new
revision. For a change of order, the image of a page moved is the one of its revision before.
When the operation may change another page (a page that shares its content, a form for a change
of order, a field filled in a form that calculates or runs a script), every page is new.

The routes are called as functions, in the process of the test, with the body the page sends.
"""

from __future__ import annotations

import base64

import pymupdf
import pytest

from app.engine import document, overlay, pages, textlayer
from app.routes import cocher as cocher_routes
from app.routes import formprep as formprep_routes
from app.routes import overlay as overlay_routes
from fixtures import e29_pdfs, e43_pdfs
from fixtures.e08_formulaires_pdfs import _widget

ZOOM = 1.0


def _pdf(n: int = 4) -> bytes:
    doc = pymupdf.open()
    for i in range(n):
        page = doc.new_page(width=300 + 20 * i, height=400)
        page.insert_text((40, 60), f"page {i}", fontsize=24)
    data = doc.tobytes()
    doc.close()
    return data


def _open(data: bytes | None = None) -> None:
    document.open_bytes(data or _pdf(), name="e42c.pdf", discard=True)


def revs() -> list:
    return document.info()["page_revisions"]


def _png(page_no: int, page_rev: int) -> bytes:
    return document.render_png(page_no, ZOOM, page_revision=page_rev)


def _fresh_png(page_no: int) -> bytes:
    return document.render_png(page_no, ZOOM, revision=document.info()["revision"])


def _before() -> tuple[list, list]:
    r = revs()
    return r, [_png(i, v) for i, v in enumerate(r)]


def _check(before: tuple[list, list], touched, order=None) -> None:
    """Every page out of ``touched`` (numbers in the document obtained) kept its revision and
    its image of before, which a fresh rendering gives again; each page of ``touched`` is new.
    ``order``: the rank each page had before (None for a new page)."""
    old_revs, old_images = before
    now = revs()
    order = order if order is not None else list(range(len(now)))
    assert len(order) == len(now)
    for i, src in enumerate(order):
        if i in touched or src is None:
            assert now[i] not in old_revs, (i, now, old_revs)
        else:
            assert now[i] == old_revs[src], (i, now, old_revs)
            assert _fresh_png(i) == old_images[src], f"page {i}: its image changed"
            assert _png(i, now[i]) == old_images[src]


def _all_new(before: tuple[list, list]) -> None:
    assert not set(revs()) & set(before[0]), (revs(), before[0])


def _token() -> str:
    with document.locked() as doc:
        return overlay.doc_token(doc)


# ---- pages.py --------------------------------------------------------------------------------

def test_rotate_declares_the_pages_turned():
    _open()
    b = _before()
    pages.rotate([1, 2], 90)
    _check(b, {1, 2})


def test_delete_keeps_the_others():
    _open()
    b = _before()
    pages.delete([1])
    _check(b, set(), order=[0, 2, 3])


def test_move_keeps_every_page_moved():
    _open()
    b = _before()
    pages.move([3], 0)
    _check(b, set(), order=[3, 0, 1, 2])


def test_insert_gives_new_pages_to_the_pages_inserted_only():
    _open()
    b = _before()
    pages.insert([(_pdf(2), "deux.pdf")], None, 1)
    _check(b, set(), order=[0, 1, None, None, 2, 3])


def test_merge_appends_new_pages_only():
    _open()
    b = _before()
    pages.merge([(_pdf(1), "un.pdf"), (_pdf(2), "deux.pdf")], None)
    _check(b, set(), order=[0, 1, 2, 3, None, None, None])


@pytest.mark.parametrize("op", ["delete", "move", "insert_form", "merge_into_form"])
def test_a_change_of_order_with_a_form_gives_every_page_new(op):
    form = e29_pdfs.other_software_form()  # three pages, /AcroForm
    _open(_pdf(3) if op == "insert_form" else form)
    b = _before()
    if op == "delete":
        pages.delete([2])
    elif op == "move":
        pages.move([2], 0)
    elif op == "insert_form":
        pages.insert([(form, "formulaire.pdf")], None, 0)
    else:
        pages.merge([(_pdf(1), "un.pdf")], None)
    _all_new(b)


# ---- overlay.py (the routes of « Ajouter ») ----------------------------------------------------

def _png_bytes(alpha: bool) -> bytes:
    n = 4 if alpha else 3
    samples = bytearray(40 * 20 * n)  # transparent with alpha, black without
    for x in range(5, 35):
        samples[(10 * 40 + x) * n:(10 * 40 + x) * n + n] = bytes([200, 0, 0, 255][:n])
    return pymupdf.Pixmap(pymupdf.csRGB, 40, 20, bytes(samples), alpha).tobytes("png")


def _handwriting() -> str:
    fonts = overlay.handwriting_fonts()
    if not fonts:
        pytest.skip("no handwriting font of the list is installed")
    return fonts[0]["id"]


def _overlay_op(kind: str, page: int) -> None:
    if kind == "text":
        overlay_routes.add_text({"page": page, "x": 50, "y": 200, "text": "Ajout", "font": "helv",
                                 "size": 14, "color": "#102030"})
    elif kind == "image":
        held = overlay.load_image(_png_bytes(False))
        overlay_routes.add_image({"page": page, "rect": [40, 150, 120, 190], "image": held["id"]})
    elif kind == "signature_text":
        overlay_routes.add_signature_text({"page": page, "x": 50, "y": 250, "text": "Signé",
                                           "font": _handwriting(), "size": 18, "color": "#000080"})
    else:
        url = "data:image/png;base64," + base64.b64encode(_png_bytes(True)).decode("ascii")
        overlay_routes.add_signature_drawing({"page": page, "rect": [40, 260, 160, 300], "png": url})


@pytest.mark.parametrize("kind", ["text", "image", "signature_text", "signature_drawing"])
def test_an_addition_declares_its_page(kind):
    _open()
    b = _before()
    _overlay_op(kind, 2)
    _check(b, {2})


def _shared_contents() -> bytes:
    """Pages 0 and 1 show one /Contents array object (a shallow page copy by qpdf)."""
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page(width=300, height=400)
    doc[0].insert_text((40, 60), "commun", fontsize=24)
    doc[2].insert_text((40, 60), "seul", fontsize=24)
    contents = doc.xref_get_key(doc[0].xref, "Contents")
    array = doc.get_new_xref()
    doc.update_object(array, contents[1] if contents[0] == "array" else f"[{contents[1]}]")
    resources = doc.xref_get_key(doc[0].xref, "Resources")[1]
    for n in (0, 1):
        doc.xref_set_key(doc[n].xref, "Contents", f"{array} 0 R")
        doc.xref_set_key(doc[n].xref, "Resources", resources)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.mark.parametrize("kind", ["text", "signature_drawing"])
def test_an_addition_on_a_page_that_shares_its_content_gives_every_page_new(kind):
    _open(_shared_contents())
    b = _before()
    _overlay_op(kind, 0)
    _all_new(b)
    # the page that shares the content did change: an image kept there would have been stale
    assert _fresh_png(1) != b[1][1]


def test_an_addition_on_a_page_alone_in_a_document_that_shares_others():
    _open(_shared_contents())
    b = _before()
    _overlay_op("text", 2)
    _check(b, {2})


# ---- textlayer.py (« Texte ») -------------------------------------------------------------------

def _text_body(page=1, **extra):
    return {"page": page, "x": 40, "y": 200, "text": "Texte modifiable", "font": "helv", "size": 14,
            "color": "#1e3c8c", **extra}


def test_textlayer_add_edit_move_delete_declare_their_page():
    _open()
    b = _before()
    made = textlayer.add(_text_body())
    _check(b, {1})
    b = _before()
    textlayer.edit({"page": 1, "id": made["id"], "text": "Retouche", "size": 18})
    _check(b, {1})
    ident = next(o["settings"]["id"] for o in _layer_objects(1) if o["settings"])
    b = _before()
    moved = textlayer.move({"page": 1, "id": ident, "x": 60, "y": 260})
    _check(b, {1})
    ident = moved["id"] if "id" in moved else next(o["settings"]["id"] for o in _layer_objects(1) if o["settings"])
    b = _before()
    textlayer.delete({"page": 1, "id": ident})
    _check(b, {1})


def _layer_objects(page_no: int) -> list:
    with document.locked() as doc:
        return textlayer._page_objects(doc, page_no)


# ---- cocher (« Cocher ») ------------------------------------------------------------------------

def test_tick_boxes_declares_its_page():
    _open()
    b = _before()
    cocher_routes.write({"page": 3, "marks": [{"x": 100, "y": 200, "side": 12, "mark": "coche"},
                                              {"x": 140, "y": 200, "side": 12, "mark": "croix"}]})
    _check(b, {3})


# ---- formprep (« Préparer ») --------------------------------------------------------------------

def _plain_form() -> bytes:
    """Three pages, two text fields on each (written by PyMuPDF, appearances drawn), page 0
    with its fields in the reverse order of the rows."""
    doc = pymupdf.open()
    for n in range(3):
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 40), f"Formulaire page {n}", fontsize=12)
        _widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"bas{n}", (50, 300, 250, 320), field_value=f"b{n}")
        _widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"haut{n}", (50, 100, 250, 120), field_value=f"h{n}")
    data = doc.tobytes()
    doc.close()
    return data


def _xrefs(page_no: int) -> list[int]:
    with document.locked() as doc:
        return [w.xref for w in doc[page_no].widgets()]


@pytest.mark.parametrize("op", ["move", "arrange", "tab_order", "rect"])
def test_a_formprep_gesture_declares_its_page(op):
    _open(_plain_form())
    b = _before()
    x = _xrefs(1)
    if op == "move":
        formprep_routes.move({"page": 1, "xrefs": [x[0]], "delta": [20, 10], "doc_token": _token()})
    elif op == "arrange":
        formprep_routes.move({"page": 1, "xrefs": [x[1]], "delta": [60, 0], "doc_token": _token()})
        b = _before()
        formprep_routes.arrange({"page": 1, "xrefs": x, "how": "left", "doc_token": _token()})
    elif op == "tab_order":
        formprep_routes.tab_order({"page": 1, "order": list(reversed(x)), "doc_token": _token()})
    else:
        formprep_routes.rect({"page": 1, "xref": x[0], "rect": [60, 300, 300, 340], "doc_token": _token()})
    _check(b, {1})


# ---- set_field (« Remplir ») --------------------------------------------------------------------

def _filled_form(extra_form: str = "", script: bool = False) -> tuple[bytes, dict]:
    """Three pages: ``simple`` (page 0), the check box ``case`` (page 0), ``lie`` a text field of
    two widgets on pages 0 and 1, ``choix`` a radio group of two buttons on pages 0 and 1,
    ``autre`` (page 2). ``script``: ``autre`` carries a keystroke script (/AA)."""
    doc = pymupdf.open()
    e29_pdfs._pages(doc, [("Remplir page 1", 0), ("Remplir page 2", 0), ("Remplir page 3", 0)])
    w = e29_pdfs._Writer(doc)
    xref = {}
    r = (72, 700, 272, 722)
    xref["simple"] = w.widget(0, r, f"/T(simple)/FT/Tx/DA(/Helv 11 Tf 0 g)/V(un)/AP<</N {w.text_ap(r, 'un')} 0 R>>")
    w.fields.append(xref["simple"])
    r = (72, 650, 90, 668)
    xref["case"] = w.widget(0, r, f"/T(case)/FT/Btn/V/Off/AS/Off/DA(/ZaDb 0 Tf 0 g)"
                                  f"/AP<</N<</Oui {w.box_ap(r, True)} 0 R/Off {w.box_ap(r, False)} 0 R>>>>")
    w.fields.append(xref["case"])
    lie = w.obj("<</T(lie)>>")
    kids = []
    for page in (0, 1):
        r = (300, 600, 500, 622)
        kids.append(w.widget(page, r, f"/Parent {lie} 0 R/AP<</N {w.text_ap(r, 'commun')} 0 R>>"))
    doc.update_object(lie, f"<</T(lie)/FT/Tx/DA(/Helv 11 Tf 0 g)/V(commun)/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    w.fields.append(lie)
    xref["lie"] = kids[0]
    choix = w.obj("<</T(choix)>>")
    buttons = []
    for page, state in ((0, "A"), (1, "B")):
        r = (72, 500, 90, 518)
        buttons.append(w.widget(page, r, f"/Parent {choix} 0 R/AS/Off/MK<</CA(l)>>"
                                         f"/AP<</N<</{state} {w.box_ap(r, True, 'l')} 0 R/Off {w.box_ap(r, False, 'l')} 0 R>>>>"))
    doc.update_object(choix, f"<</T(choix)/FT/Btn/Ff 49152/V/Off/DA(/ZaDb 0 Tf 0 g)"
                             f"/Kids[{buttons[0]} 0 R {buttons[1]} 0 R]>>")
    w.fields.append(choix)
    xref["choix"] = buttons[0]
    r = (72, 400, 272, 422)
    aa = "/AA<</K<</S/JavaScript/JS(event.rc = true;)>>>>" if script else ""
    xref["autre"] = w.widget(2, r, f"/T(autre)/FT/Tx/DA(/Helv 11 Tf 0 g)/V(trois){aa}"
                                   f"/AP<</N {w.text_ap(r, 'trois')} 0 R>>")
    w.fields.append(xref["autre"])
    if "CO" in extra_form:
        extra_form = extra_form.replace("CO", f"/CO[{xref['autre']} 0 R]")
    w.finish(extra_form)
    data = doc.tobytes()
    doc.close()
    return data, xref


def _fill(xref: int, page: int, value) -> None:
    overlay_routes.set_field({"page": page, "xref": xref, "value": value, "doc_token": _token()})


@pytest.mark.parametrize("name, value, touched", [
    ("simple", "deux", {0}),
    ("case", True, {0}),
    ("lie", "change", {0, 1}),
    ("choix", True, {0, 1}),
])
def test_filling_a_field_declares_the_pages_of_that_field(name, value, touched):
    data, xref = _filled_form()
    _open(data)
    b = _before()
    _fill(xref[name], 0, value)
    _check(b, touched)


def test_filling_the_field_of_page_three_keeps_pages_one_and_two():
    data, xref = _filled_form()
    _open(data)
    b = _before()
    _fill(xref["autre"], 2, "quatre")
    _check(b, {2})


@pytest.mark.parametrize("extra, script", [("CO", False), ("", True),
                                           ("/XFA[(form)]", False)])
def test_filling_a_field_of_a_form_that_calculates_or_runs_a_script_gives_every_page_new(extra, script):
    data, xref = _filled_form(extra, script)
    _open(data)
    b = _before()
    _fill(xref["simple"], 0, "deux")
    _all_new(b)


def test_filling_a_field_of_a_document_that_opens_with_a_script_gives_every_page_new():
    data, xref = _filled_form()
    doc = pymupdf.open("pdf", data)
    js = doc.get_new_xref()
    doc.update_object(js, "<</S/JavaScript/JS(app.alert(1);)>>")
    doc.xref_set_key(doc.pdf_catalog(), "OpenAction", f"{js} 0 R")
    data = doc.tobytes()
    doc.close()
    _open(data)
    b = _before()
    _fill(xref["simple"], 0, "deux")
    _all_new(b)


def test_filling_a_field_of_a_flagged_form_declares_its_page_and_what_the_settling_redrew():
    """A form that asks to be redrawn (/NeedAppearances true, no appearance), as ReportLab
    writes one: the settling of step 43 redraws the widgets touched, page by page."""
    _open(e43_pdfs.flagged(e43_pdfs.no_appearance_form()))
    with document.locked() as doc:
        xref = next(w.xref for w in doc[0].widgets() if w.field_name == "nom0")
    b = _before()
    _fill(xref, 0, "Martin")
    _check(b, {0})


def test_filling_a_field_whose_appearance_another_page_shares_gives_every_page_new():
    """``garbage=4`` writes one appearance stream for two equal widgets of two pages."""
    doc = pymupdf.open()
    for n in range(2):
        page = doc.new_page(width=595, height=842)
        _widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"vide{n}", (50, 100, 250, 120), field_value="")
    data = doc.tobytes(garbage=4)
    doc.close()
    _open(data)
    with document.locked() as d:
        aps = [d.xref_get_key(w.xref, "AP/N") for p in d for w in p.widgets()]
        xref = next(d[0].widgets()).xref
    assert aps[0] == aps[1], "the precondition: one appearance stream for both widgets"
    b = _before()
    _fill(xref, 0, "rempli")
    _all_new(b)
