"""Step 69, engine: the points of the JavaScript left by step 68.

Point 2: a script in the /JS of an action whose /S is not /JavaScript (calculation, keystroke,
format, validation of a field, action of a page, opening action of the document) is read by the
analysis and classed suspect, with its trigger. MuPDF runs none of them at the calculation, the
keystroke, the validation, the page or the document; it runs the format when the field is drawn,
and an output called there is refused (the event callback says « refused »).
Point 3: two healthy calculations chained by /Next, the second calling a function of the first, are
calculations and the banner stays normal; a chain with an output stays « output », one with a name
declared nowhere stays « suspect ».
Point 4: the numbers the analysis shows carry the no-break space of the thousands.
Point 8: ``calculations`` gives the inputs and the result of every calculation, read without
running, also for the usual calculations the editor makes itself.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import javascript as js
from fixtures import e68_pdfs as f
from test_e68_b21_au_dela_de_500_scripts_l import _flooded
from test_e68_b24_un_long_script_partage_par_64 import _shared

URL = "http://x.invalid/"


def _lit(code: str) -> str:
    return "(" + code.replace("(", "\\(").replace(")", "\\)") + ")"


def _two(where: str, action: str) -> pymupdf.Document:
    """Fields « a » and « total »; ``action`` put at ``where``: a key of /AA of « total » (C, K, F,
    V), the opening of the page (PO) or of the document (OA)."""
    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("a", "total")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(50, 50 + 50 * i, 250, 75 + 50 * i)
        page.add_widget(w)
    total = [x for x in page.widgets() if x.field_name == "total"][0].xref
    if where in ("C", "K", "F", "V"):
        doc.xref_set_key(total, "AA", "<</%s %s>>" % (where, action))
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % total)
    elif where == "PO":
        doc.xref_set_key(page.xref, "AA", "<</O %s>>" % action)
    else:
        doc.xref_set_key(doc.pdf_catalog(), "OpenAction", action)
    return pymupdf.open("pdf", doc.tobytes())


STRAY = "<</S/Foo/JS (event.value=\"HIDDEN\"; app.alert\\(\"RAN\"\\); app.launchURL\\(\"%s\"\\);)>>" % URL
TRIGGERS = {"C": "calcul", "K": "frappe", "F": "format", "V": "validation",
            "PO": "ouverture de la page", "OA": "ouverture du document"}


# ---- point 2 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("where", list(TRIGGERS))
def test_a_script_of_an_action_not_of_type_javascript_is_suspect_with_its_trigger(where):
    scripts = js.analyse(_two(where, STRAY))
    assert [(s["class"], s["trigger"]) for s in scripts] == [(js.SUSPECT, TRIGGERS[where])], scripts
    assert scripts[0]["reason"] == js.STRAY_REASON.format(kind="Foo")
    assert "launchURL" in scripts[0]["head"]
    assert js.dangerous(scripts)


def _run_everything(doc):
    """Allowed: every gesture MuPDF runs a script at (calculation, keystroke, drawing)."""
    js.take_messages()
    js.activate(doc)
    try:
        js._calculate(doc)
        page = doc[0]
        total = [x for x in page.widgets() if x.field_name == "total"][0]
        js.run_change(doc, total.xref, None)
        total.field_value = "5"
        total.update()
        js._redraw(doc)
        page = doc[0]
        return js.take_messages(), page.get_text(), js.field_value(doc, total.xref)
    finally:
        js.deactivate(doc)


@pytest.mark.parametrize("where", ["C", "K", "V", "PO", "OA"])
def test_mupdf_runs_no_such_script_at_calculation_keystroke_validation_page_or_document(where):
    messages, text, value = _run_everything(_two(where, STRAY))
    assert messages == [] and "HIDDEN" not in text and value == "5", (messages, value)


def test_the_format_of_an_action_not_of_type_javascript_never_runs_at_the_drawing():
    # MuPDF reads /AA/F/JS whatever /S (B03): the Editor puts such a /JS aside before it enables
    # MuPDF's JavaScript, so the drawing finds no script, and nothing has to be refused
    messages, text, _value = _run_everything(_two("F", STRAY))
    kinds = [(m["kind"], m["text"]) for m in messages]
    assert kinds == [] and "HIDDEN" not in text, (kinds, text)


def test_a_file_with_a_stray_script_is_never_allowed_and_stays_unchanged():
    # B02, B03: MuPDF would run /AA/C/JS or /AA/F/JS whatever /S, so such a file never gets
    # MuPDF's JavaScript, whatever the choice; nothing of the document is written
    doc = _two("C", STRAY)
    objects = lambda d: [d.xref_object(x, compressed=True) for x in range(1, d.xref_length())]
    before = objects(doc)
    assert js.has_stray(doc)
    js.choose("opening", True, doc)
    assert js.allowed("opening", doc) is False
    js.activate(doc)
    assert not js.active(doc)
    assert objects(doc) == before


# ---- point 3 ------------------------------------------------------------------------------------

def _chain(second: str):
    action = "<</C <</S/JavaScript/JS %s/Next <</S/JavaScript/JS %s>> >> >>" % (
        _lit("function dbl(x){return x*2;}"), _lit(second))
    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("a", "total")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(50, 50 + 50 * i, 250, 75 + 50 * i)
        page.add_widget(w)
    total = [x for x in page.widgets() if x.field_name == "total"][0].xref
    doc.xref_set_key(total, "AA", action)
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % total)
    return pymupdf.open("pdf", doc.tobytes())


def test_two_healthy_calculations_chained_by_next_are_calculations_and_the_banner_stays_normal():
    scripts = js.analyse(_chain('event.value=dbl(this.getField("a").value);'))
    assert [s["class"] for s in scripts] == [js.CALCULATION, js.CALCULATION], scripts
    assert not js.dangerous(scripts)


def test_a_chain_with_an_output_stays_output():
    scripts = js.analyse(_chain('app.launchURL("%s"); event.value=dbl(1);' % URL))
    assert js.OUTPUT in {s["class"] for s in scripts} and js.dangerous(scripts), scripts


def test_a_link_calling_a_name_declared_nowhere_stays_suspect():
    scripts = js.analyse(_chain("event.value=triple(1);"))
    assert js.SUSPECT in {s["class"] for s in scripts} and js.dangerous(scripts), scripts
    assert any("triple" in s["reason"] for s in scripts), scripts


# ---- point 4 ------------------------------------------------------------------------------------

def test_shown_number_spaces_the_thousands():
    assert js.shown_number(500) == "500"
    assert js.shown_number(50_000) == "50 000"
    assert js.shown_number(1_000_000) == "1 000 000"


def _limit(doc) -> str:
    capped = [s for s in js.analyse(doc) if s["key"] == "limit"]
    assert len(capped) == 1, capped
    return capped[0]["reason"]


def test_the_three_limits_say_their_number_with_the_space_of_the_thousands():
    assert _limit(pymupdf.open("pdf", _shared())).startswith("Plus de 1 000 000 caractères")
    assert _limit(_flooded()).startswith("Plus de 500 scripts")
    d = pymupdf.open()
    d.new_page()
    acts = []
    for _ in range(64):
        a = d.get_new_xref()
        d.update_object(a, "<</S/Named/N/NextPage>>")
        acts.append(a)
    arr = d.get_new_xref()
    d.update_object(arr, "[" + " ".join(f"{a} 0 R" for a in acts) + "]")
    links = " ".join(f"<</Type/Annot/Subtype/Link/Rect [0 0 10 10]/A {arr} 0 R>>" for _ in range(1000))
    d.xref_set_key(d[0].xref, "Annots", "[" + links + "]")
    assert _limit(pymupdf.open("pdf", d.tobytes())).startswith("Plus de 50 000 objets")


# ---- point 8 ------------------------------------------------------------------------------------

def test_calculations_give_inputs_and_result_without_running():
    doc = pymupdf.open("pdf", f.human_scripts_pdf())
    assert js.calculations(doc) == [
        {"result": "produit_b4_l4", "inputs": ["produit_b4_l1", "produit_b4_l2", "produit_b4_l3"]},
        {"result": "ecart_b5_l3_inv1", "inputs": ["ecart_b5_l1_inv1", "ecart_b5_l2_inv1"]},
        {"result": "rapport_b2_bloc_5_l9", "inputs": ["rapport_b2_bloc_5_l7", "rapport_b2_bloc_5_l8"]}]
    assert pymupdf.mupdf.pdf_js_supported(pymupdf._as_pdf_document(doc)) == 0   # nothing ran


def test_calculations_of_the_usual_kinds_read_their_inputs():
    got = {c["result"]: c["inputs"] for c in js.calculations(pymupdf.open("pdf", f.simple_calculate_pdf()))}
    assert got == {"somme": ["a", "b", "c"], "produit": ["a", "b", "c"], "moyenne": ["a", "b", "c"],
                   "minimum": ["a", "b", "c"], "maximum": ["a", "b", "c"],
                   "fois": ["a", "b"], "moins": ["a", "b"], "divise": ["a", "b"]}


def test_a_stray_script_past_the_caps_of_the_analysis_is_still_refused():
    # review t2: a file read in part by the analysis (more than 500 scripts) is searched again
    doc = _flooded()
    assert any(s.get("key") == "limit" for s in js.analyse(doc))
    assert not js.has_stray(doc)  # every action of the flood is of type JavaScript
    total = [w for w in doc[0].widgets() if w.field_name == "total"][0].xref
    doc.xref_set_key(total, "AA", "<</C <</S/Named/N/Print/JS (event.value=1;)>>>>")
    assert any(s.get("key") == "limit" for s in js.analyse(doc))
    assert js.has_stray(doc)
