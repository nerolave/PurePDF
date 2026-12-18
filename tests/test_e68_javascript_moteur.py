"""Step 68, engine and routes: the JavaScript of a PDF analysed without running it, allowed on demand,
its calculations done by MuPDF in this process, the usual ones done by the Editor itself when blocked.

Recette 68: point 1 (analysis), 2 (what the banner reads), 4 (execution, outputs refused, alerts),
5 (default « Bloqué »), 6 (choice kept by content), 7 (values saved with their appearance), 8 (usual
calculations without JavaScript), 9 (the three scripts of the human: 9 000 €, 1 500 €, 4,80 %).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pymupdf
import pytest

from app.engine import document, javascript
from fixtures import e08_formulaires_pdfs as f8
from fixtures import e68_pdfs as f

mu = pymupdf.mupdf


def _call(server, path, body=None, method=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(server.url + path, data=data, method=method or ("POST" if body is not None else "GET"),
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def _fields(server):
    status, reply = _call(server, "/api/overlay/fields")
    assert status == 200, reply
    return reply, {x["name"]: x for x in reply["fields"]}


def _fill(server, values):
    for name, value in values.items():
        reply, by = _fields(server)
        field = by[name]
        status, got = _call(server, "/api/overlay/field", {"page": field["page"], "xref": field["xref"],
                                                           "value": value, "doc_token": reply["doc_token"]})
        assert status == 200, got
    return _fields(server)[1]


def _computed(by):
    return {name: by[name]["value"] for name in f.OUTPUTS}


# ---- point 1: analysis, never run -------------------------------------------------------------

def test_each_script_is_classed_with_its_trigger_field_and_page_without_running():
    doc = pymupdf.open("pdf", f.human_scripts_pdf())
    scripts = javascript.analyse(doc)
    assert [(s["class"], s["trigger"], s["field"], s["page"]) for s in scripts] == [
        ("calculation", "calcul", "produit_b4_l4", 1),
        ("calculation", "calcul", "ecart_b5_l3_inv1", 1),
        ("calculation", "calcul", "rapport_b2_bloc_5_l9", 1)]
    assert all(s["head"].startswith("var d=this;function lire(n)") for s in scripts)
    assert "€" in scripts[0]["head"] or len(scripts[0]["head"]) <= javascript.HEAD_CHARS + 1
    assert mu.pdf_js_supported(pymupdf._as_pdf_document(doc)) == 0  # nothing ran


@pytest.mark.parametrize("build, expected", [
    (f.output_pdf, [("output", "calcul")]),
    (f.suspect_pdf, [("suspect", "calcul")]),
    (f8.javascript_pdf, [("interaction", "ouverture du document"), ("calculation", "format"),
                         ("interaction", "validation")]),
    (f8.javascript_page_pdf, [("interaction", "ouverture de la page")]),
    (f8.javascript_names_pdf, [("calculation", "script du document, à l'ouverture")]),
])
def test_classes_of_output_suspect_interaction_and_their_triggers(build, expected):
    doc = pymupdf.open("pdf", build())
    assert [(s["class"], s["trigger"]) for s in javascript.analyse(doc)] == expected


@pytest.mark.parametrize("code, cls", [
    ('event.value = this.getField("a").value * 2;', "calculation"),
    ('AFSimple_Calculate("SUM", new Array ("a", "b"));', "calculation"),
    ('app.alert("x");', "interaction"),
    ('this.print();', "interaction"),
    ('this.pageNum++;', "interaction"),
    ('this.submitForm("http://x.invalid");', "output"),
    ('app.launchURL("http://x.invalid");', "output"),
    ('this.mailDoc(true);', "output"),
    ('app.launch("calc.exe");', "output"),
    ('this.exportDataObject({cName: "a"});', "output"),
    ('app.openDoc("autre.pdf");', "output"),
    ('eval("1");', "suspect"),
    ('var s = unescape("%41%42");', "suspect"),
    ('var s = String.fromCharCode(65);', "suspect"),
    ('var s = "' + "QUJD" * 80 + '";', "suspect"),
    ('mysteryCall(1);', "suspect"),
])
def test_classify_reads_the_text_only(code, cls):
    got, reason = javascript.classify(code)
    assert got == cls, reason
    assert reason.endswith(".")


def test_an_xfa_form_and_a_script_out_of_the_known_places_are_suspect():
    doc = pymupdf.open("pdf", f.human_scripts_pdf())
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/XFA", "[(template) (<x/>)]")
    stray = doc.get_new_xref()
    doc.update_object(stray, "<< /S /JavaScript /JS (var a = 1;) >>")
    doc = pymupdf.open("pdf", doc.tobytes())
    found = [(s["class"], s["trigger"]) for s in javascript.analyse(doc)]
    assert len(found) == 5 and found.count(("calculation", "calcul")) == 3
    assert ("suspect", "formulaire XFA") in found and ("suspect", "autre endroit du fichier") in found


# ---- points 2, 4, 5, 9: blocked by default, allowed runs the scripts of the human --------------

def test_blocked_by_default_no_value_of_the_human_scripts_appears(make_server):
    server = make_server()
    document.open_bytes(f.human_scripts_pdf(), name="recueil.pdf")
    status, state = _call(server, "/api/javascript")
    assert status == 200 and state["javascript"] is True and state["allowed"] is False
    assert state["default"] == "bloque" and state["dangerous"] is False
    assert state["counts"] == {"calculation": 3, "interaction": 0, "output": 0, "suspect": 0}
    by = _fill(server, f.VALUES)
    assert _computed(by) == {name: "" for name in f.OUTPUTS}


def test_allowed_the_three_scripts_give_9000_1500_and_4_80(make_server, tmp_path):
    server = make_server()
    document.open_bytes(f.human_scripts_pdf(), name="recueil.pdf")
    _fill(server, f.VALUES)  # typed while blocked: the activation computes them at once
    status, state = _call(server, "/api/javascript", {"allowed": True})
    assert status == 200 and state["allowed"] is True and state["info"]["can_undo"]
    by = _fields(server)[1]
    assert _computed(by) == f.EXPECTED
    # a change of one field computes again, in the order of /CO
    by = _fill(server, {"produit_b4_l1": "3"})
    assert by["produit_b4_l4"]["value"] == "13 500 €"
    # point 7: written with their appearance, read by any reader; the shim is not in the file
    target = tmp_path / "rempli.pdf"
    document.save(str(target))
    data = target.read_bytes()
    assert b"__editeurPdf" not in data
    saved = pymupdf.open(target)
    page = saved[0]
    shown = {w.field_name: page.get_text("text", clip=w.rect).strip() for w in page.widgets()}
    assert shown["produit_b4_l4"] == "13 500 €"
    assert shown["ecart_b5_l3_inv1"] == "1 500 €" and shown["rapport_b2_bloc_5_l9"] == "4,80 %"


def test_an_output_is_refused_even_allowed_and_an_alert_is_said(make_server):
    server = make_server()
    document.open_bytes(f.output_pdf(), name="sortie.pdf")
    status, state = _call(server, "/api/javascript")
    assert state["dangerous"] is True and state["counts"]["output"] == 1
    status, reply = _call(server, "/api/javascript", {"allowed": True})
    assert status == 409 and reply["error"] == "javascript_confirm"
    status, state = _call(server, "/api/javascript", {"allowed": True, "confirm": True})
    assert status == 200 and state["allowed"] is True
    _call(server, "/api/javascript")  # drains what the activation said
    by = _fill(server, f.VALUES)
    assert by["produit_b4_l4"]["value"] == "9 000 €"
    messages = _call(server, "/api/javascript")[1]["messages"]
    kinds = {(m["kind"], m["text"]) for m in messages}
    assert ("alert", "Bonjour du PDF") in kinds
    assert ("refused", "adresse web") in kinds and ("refused", "envoi du formulaire") in kinds


def test_blocked_again_stops_the_scripts(make_server):
    server = make_server()
    document.open_bytes(f.human_scripts_pdf(), name="recueil.pdf")
    _call(server, "/api/javascript", {"allowed": True})
    _call(server, "/api/javascript", {"allowed": False})
    by = _fill(server, f.VALUES)
    assert _computed(by) == {name: "" for name in f.OUTPUTS}
    with document.locked() as doc:
        assert javascript.active(doc) is False


# ---- point 6: kept by the content of the file --------------------------------------------------

def test_the_choice_is_kept_for_the_same_content_and_asked_again_for_another(make_server, tmp_path):
    server = make_server()
    data = f.human_scripts_pdf()
    document.open_bytes(data, name="recueil.pdf")
    _call(server, "/api/javascript", {"allowed": True})
    document.open_bytes(data, name="recueil.pdf", discard=True)
    state = _call(server, "/api/javascript")[1]
    assert state["allowed"] is True and state["remembered"] is True
    changed = pymupdf.open("pdf", data)
    changed.set_metadata({"title": "changé par un autre programme"})
    document.open_bytes(changed.tobytes(), name="recueil.pdf", discard=True)
    state = _call(server, "/api/javascript")[1]
    assert state["allowed"] is False and state["remembered"] is False
    # a save by the Editor of a file allowed keeps it allowed
    _call(server, "/api/javascript", {"allowed": True})
    _fill(server, {"produit_b4_l1": "5"})
    target = tmp_path / "enregistre.pdf"
    document.save(str(target))
    assert _call(server, "/api/javascript")[1]["allowed"] is True
    document.open_path(str(target), discard=True)
    assert _call(server, "/api/javascript")[1]["allowed"] is True


def test_the_default_of_options_allows_a_clean_file_never_a_red_one(make_server):
    server = make_server()
    assert _call(server, "/api/javascript/defaut")[1] == {"defaut": "bloque"}
    assert _call(server, "/api/javascript/defaut", {"defaut": "partout"}, "PUT")[0] == 422
    assert _call(server, "/api/javascript/defaut", {"defaut": "autorise"}, "PUT")[1] == {"defaut": "autorise"}
    document.open_bytes(f.human_scripts_pdf(), name="recueil.pdf")
    assert _call(server, "/api/javascript")[1]["allowed"] is True
    document.open_bytes(f.output_pdf(), name="sortie.pdf", discard=True)
    assert _call(server, "/api/javascript")[1]["allowed"] is False


# ---- point 8: the usual calculations, JavaScript blocked ---------------------------------------

def test_blocked_the_editor_does_sum_product_average_minimum_maximum_and_simple_notation(make_server):
    server = make_server()
    document.open_bytes(f.simple_calculate_pdf(), name="usuels.pdf")
    assert _call(server, "/api/javascript")[1]["allowed"] is False
    by = _fill(server, {"a": "2", "b": "3", "c": "4,5"})
    got = {name: by[name]["value"] for name in ("somme", "produit", "moyenne", "minimum", "maximum",
                                                 "fois", "moins", "divise")}
    assert got == {"somme": "9.5", "produit": "27", "moyenne": "3.166666666667", "minimum": "2",
                   "maximum": "4.5", "fois": "6", "moins": "-1", "divise": "0.666666666667"}
    with document.locked() as doc:
        assert javascript.active(doc) is False  # no code of the PDF ran


def test_blocked_a_script_of_the_user_is_never_imitated():
    doc = pymupdf.open("pdf", f8.javascript_calc_pdf())
    assert javascript.builtin_calculate(doc) is False
    assert javascript._builtin('event.value = this.getField("montant").value * 2;') is None
    assert javascript._builtin("/** BVCALC a*b; app.alert(1) EVCALC **/") is None
