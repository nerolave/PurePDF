"""Step 69 in Chromium, the real chain (page, server, engine): recette points 2, 3, 4, 6 and 7.

Point 2: a script of an action whose /S is not /JavaScript makes the banner red, and « Détails » shows
it « Suspect » with its trigger, its field and the reason. Point 3: two healthy calculations chained
by /Next leave the banner normal. Point 4: a count of scripts carries the space of the thousands.
Point 6: « Détails du JavaScript » in « Protection » opens the details at any time, banner closed,
JavaScript allowed or blocked, and only for a PDF with JavaScript. Point 7: a click on a script of the
details shows its page and frames the field where it acts; a script of the opening of the document
says it acts at no place; the frame goes at the second click and when the details close, and the PDF
saved does not change.
"""

from __future__ import annotations

import json
import re

import pymupdf
from playwright.sync_api import expect

from fixtures import e68_pdfs as f
from test_e69_javascript_moteur import STRAY, _chain, _two

DANGER = re.compile(r"(^|\s)js-danger(\s|$)")


def _open(page, ui, data, name, pages=1):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    page.wait_for_function("() => window.EditorJavascript && EditorJavascript.state()"
                           " && EditorJavascript.state().open_id !== undefined")


def _details_from_banner(page):
    page.locator("#js-banner").get_by_role("button", name="Détails").click()
    expect(page.locator("#js-details-list")).to_be_visible()
    return page.locator("#js-details-list .js-item")


# ---- point 2 ------------------------------------------------------------------------------------

def test_a_script_of_an_action_not_of_type_javascript_is_red_and_shown_suspect_with_its_trigger(page, ui):
    _open(page, ui, _two("F", STRAY).tobytes(), "foo.pdf")
    banner = page.locator("#js-banner")
    expect(banner).to_have_class(DANGER)
    expect(page.locator("#js-banner-text")).to_have_text("Ce PDF contient 1 script suspect. Lisez les détails avant de l'activer.")
    items = _details_from_banner(page)
    expect(items).to_have_count(1)
    expect(items.locator(".js-class")).to_have_text("Suspect")
    expect(items.locator(".js-where")).to_have_text("format, champ « total », page 1")
    expect(items.locator(".js-reason")).to_have_text(
        "Script rangé dans une action de type « Foo » et non JavaScript : un montage qui cache "
        "un script, son effet ne se lit pas sans l'exécuter.")


# ---- point 3 ------------------------------------------------------------------------------------

def test_two_healthy_calculations_chained_by_next_leave_the_banner_normal(page, ui):
    _open(page, ui, _chain('event.value=dbl(this.getField("a").value);').tobytes(), "chaine.pdf")
    expect(page.locator("#js-banner-text")).to_have_text("Ce PDF contient 2 calculs automatiques, rien qui sorte du fichier.")
    expect(page.locator("#js-banner")).not_to_have_class(DANGER)
    expect(page.locator("#js-banner").get_by_role("button", name="Activer les calculs")).to_be_visible()


def test_a_chain_with_an_output_stays_red(page, ui):
    _open(page, ui, _chain('app.launchURL("http://x.invalid/"); event.value=dbl(1);').tobytes(), "chaine-rouge.pdf")
    expect(page.locator("#js-banner")).to_have_class(DANGER)
    expect(page.locator("#js-banner").get_by_role("button", name="Activer les calculs")).to_have_count(0)


# ---- point 4 ------------------------------------------------------------------------------------

def test_a_count_of_scripts_on_the_page_carries_the_space_of_the_thousands(page, ui):
    def bigger(route):
        reply = route.fetch()
        body = reply.json()
        if route.request.method == "GET" and body.get("javascript"):
            body["counts"] = {"calculation": 1234, "interaction": 0, "output": 0, "suspect": 0}
        route.fulfill(response=reply, body=json.dumps(body))

    page.route("**/api/javascript", bigger)
    _open(page, ui, f.human_scripts_pdf(), "compte.pdf")
    expect(page.locator("#js-banner-text")).to_have_text(
        "Ce PDF contient 1 234 calculs automatiques, rien qui sorte du fichier.")


# ---- point 6 ------------------------------------------------------------------------------------

def _entry(page):
    return page.locator("#side").get_by_role("button", name="Détails du JavaScript", exact=True)


def test_details_of_the_javascript_open_from_protection_banner_closed_blocked_or_allowed(page, ui):
    _open(page, ui, f.human_scripts_pdf(), "protection.pdf")
    page.locator("#js-banner").get_by_role("button", name="Laisser bloqué").click()
    expect(page.locator("#js-banner")).to_be_hidden()
    ui.open_task(page, "Protection")
    _entry(page).click()
    expect(page.get_by_role("heading", name="JavaScript du PDF")).to_be_visible()
    expect(page.locator("#js-details-list .js-item")).to_have_count(3)
    page.get_by_role("button", name="Laisser bloqué").click()   # closes the details, still blocked
    expect(page.locator("#js-details-list")).to_have_count(0)
    ui.open_task(page, "Protection")
    page.locator("#protection-javascript").click()
    expect(page.locator("#protection-javascript")).to_have_text("JavaScript autorisé")
    _entry(page).click()
    expect(page.locator("#js-details-list .js-item")).to_have_count(3)


def test_no_entry_for_a_pdf_without_javascript(page, ui):
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), "Sans script")
    _open(page, ui, doc.tobytes(), "sans.pdf")
    ui.open_task(page, "Protection")
    expect(page.locator("#protection-javascript")).to_have_count(0)
    expect(_entry(page)).to_have_count(0)


# ---- point 7 ------------------------------------------------------------------------------------

def _two_pages() -> bytes:
    """Page 1: field « a » with a keystroke script, and an opening script of the document;
    page 2: fields « x » and « total », the calculation of « total »."""
    doc = pymupdf.open()
    for n in (1, 2):
        doc.new_page(width=595, height=842).insert_text((50, 40), f"Page {n}", fontsize=14)
    places = {"a": (0, (230, 100, 430, 118)), "x": (1, (230, 200, 430, 218)), "total": (1, (230, 500, 430, 518))}
    xrefs = {}
    for name, (n, rect) in places.items():
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(rect)
        w.field_value = ""
        doc[n].add_widget(w)
        xrefs[name] = w.xref
    doc.xref_set_key(xrefs["a"], "AA", "<</K <</S/JavaScript/JS (event.rc = true;)>> >>")
    doc.xref_set_key(xrefs["total"], "AA",
                     "<</C <</S/JavaScript/JS (event.value = this.getField\\(\"x\"\\).value * 2;)>> >>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % xrefs["total"])
    doc.xref_set_key(doc.pdf_catalog(), "OpenAction", "<</S/JavaScript/JS (var z = 1;)>>")
    return doc.tobytes()


def _centre(box):
    return (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def test_a_click_on_a_script_shows_its_page_and_frames_its_field_then_the_frame_goes(page, ui, tmp_path):
    data = _two_pages()
    _open(page, ui, data, "endroits.pdf", pages=2)
    revision = page.evaluate("Editor.state.doc.revision")
    items = _details_from_banner(page)
    expect(items).to_have_count(3)
    total = items.filter(has_text="champ « total »")
    total.click()
    mark = page.locator("#page-column .page-slot[data-page='1'] .js-mark")
    expect(mark).to_have_count(1)
    field = page.locator("#form-layer").get_by_label("total", exact=True)
    expect(field).to_be_visible()
    m, fb = mark.bounding_box(), field.bounding_box()
    assert abs(_centre(m)[0] - _centre(fb)[0]) < 2 and abs(_centre(m)[1] - _centre(fb)[1]) < 2, (m, fb)
    assert m["width"] >= fb["width"] and m["width"] < fb["width"] + 10, (m, fb)
    v = page.locator("#viewer").bounding_box()
    assert m["y"] >= v["y"] and m["y"] + m["height"] <= v["y"] + v["height"], (m, v)   # on screen
    expect(page.locator("#js-details-list")).to_be_visible()   # the details stay open
    # the second click on the same script puts the frame away
    total.click()
    expect(page.locator(".js-mark")).to_have_count(0)
    # a script of page 1 brings page 1 back and frames « a »
    items.filter(has_text="champ « a »").click()
    first = page.locator("#page-column .page-slot[data-page='0'] .js-mark")
    expect(first).to_have_count(1)
    m = first.bounding_box()
    v = page.locator("#viewer").bounding_box()
    assert m["y"] >= v["y"] and m["y"] + m["height"] <= v["y"] + v["height"], (m, v)
    # the opening of the document acts at no place: said, nothing framed
    opening = items.filter(has_text="ouverture du document")
    opening.click()
    expect(page.locator(".js-mark")).to_have_count(0)
    expect(opening.locator(".js-noplace")).to_have_text(
        "Ce script n'agit pas à un endroit d'une page (ouverture du document, document) : rien à montrer.")
    # a frame, then the details closed: the frame goes
    total.click()
    expect(page.locator(".js-mark")).to_have_count(1)
    page.locator("#js-details-keep").click()
    expect(page.locator("#js-details-list")).to_have_count(0)
    expect(page.locator(".js-mark")).to_have_count(0)
    # nothing was written in the PDF
    assert page.evaluate("Editor.state.doc.revision") == revision
    expect(page.locator("#doc-modified")).to_be_hidden()
    out = tmp_path / "endroits-enregistre.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    expect(page.get_by_role("dialog", name="Enregistrer sous")).to_be_visible()
    page.get_by_label("Chemin du fichier").fill(str(out))
    page.get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    before, after = pymupdf.open("pdf", data), pymupdf.open(out)
    shape = lambda d: [sorted((a.type[1], tuple(round(v) for v in a.rect)) for a in p.annots(types=None) or [])
                       + sorted((w.field_name, tuple(round(v) for v in w.rect)) for w in p.widgets())
                       for p in d]
    assert shape(after) == shape(before)
