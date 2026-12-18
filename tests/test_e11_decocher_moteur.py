"""Step 11, recipe point 10, engine side: a radio group (and a check box) set back to Off.

``check_field`` accepts ``false`` for a radio button and ``set_field`` writes it on the
whole group: /V /Off on the field (on the common parent, or on each sibling widget of a
« flat » group without parent), /AS /Off on every widget of the group, the other fields
unchanged. Any value other than true or false, a read only field and a widget without
appearance are refused as before. Undo gives the choice back, redo unchooses again.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError
from fixtures import e08_formulaires_pdfs as f
from test_e08_b19_choisir_un_bouton_d_un_groupe import _flat_group_pdf

NATURE = "Nature"


def _open(data, name="formulaire.pdf"):
    document.open_bytes(data, name=name)


def _fields():
    with document.locked() as doc:
        return overlay.list_fields(doc)["fields"]


def _radios(name=NATURE):
    return [x for x in _fields() if x["kind"] == "radio" and x["name"] == name]


def _set(field, value):
    with document.locked() as doc:
        args = overlay.check_field(doc, field["page"], field["xref"], value)
        document.apply("set_field", lambda d: overlay.set_field(d, **args), label="Remplissage d'un champ")


def _others(name=NATURE):
    """The other fields as the page reads them: what must not change."""
    return [(x["name"], x["kind"], x.get("value"), x.get("values")) for x in _fields() if x["name"] != name]


def _saved_states(tmp_path, name):
    """(/V of the field, /AS of the widget) for each widget of `name`, read in the saved file reopened."""
    target = tmp_path / "decoche.pdf"
    document.save(str(target))
    doc = pymupdf.open(target)
    try:
        out = []
        for page in doc:
            for w in page.widgets():
                if w.field_name != name:
                    continue
                kind, parent = doc.xref_get_key(w.xref, "Parent")
                holder = int(parent.split()[0]) if kind == "xref" else w.xref
                out.append((doc.xref_get_key(holder, "V")[1], doc.xref_get_key(w.xref, "AS")[1]))
        return out
    finally:
        doc.close()


def test_false_unchooses_a_radio_group_with_a_parent(tmp_path):
    _open(f.kinds_pdf())
    sci = _radios()[2]
    _set(sci, True)
    assert [r["value"] for r in _radios()] == [False, False, True]  # precondition: one chosen
    before = _others()
    _set(_radios()[2], False)
    assert [r["value"] for r in _radios()] == [False, False, False]
    assert _others() == before
    assert _saved_states(tmp_path, NATURE) == [("/Off", "/Off")] * 3


def test_false_unchooses_a_flat_group_on_every_sibling(tmp_path):
    _open(_flat_group_pdf(), name="nature.pdf")
    radios = _radios("nature")
    assert [r["value"] for r in radios] == [True, False, False]  # precondition: RP chosen
    _set(radios[0], False)
    assert [r["value"] for r in _radios("nature")] == [False, False, False]
    assert _saved_states(tmp_path, "nature") == [("/Off", "/Off")] * 3


def test_false_on_a_button_not_chosen_of_the_group_clears_the_group_too():
    _open(_flat_group_pdf(), name="nature.pdf")
    _set(_radios("nature")[1], False)
    assert [r["value"] for r in _radios("nature")] == [False, False, False]


def test_undo_gives_the_choice_back_and_redo_unchooses_again():
    _open(f.kinds_pdf())
    _set(_radios()[1], True)
    _set(_radios()[1], False)
    assert [r["value"] for r in _radios()] == [False, False, False]
    document.undo()
    assert [r["value"] for r in _radios()] == [False, True, False]
    document.redo()
    assert [r["value"] for r in _radios()] == [False, False, False]


def test_a_check_box_still_unticks():
    _open(f.kinds_pdf())
    accord = [x for x in _fields() if x["name"] == "accord"][0]
    _set(accord, True)
    _set(accord, False)
    assert [x for x in _fields() if x["name"] == "accord"][0]["value"] is False


@pytest.mark.parametrize("value", ["Off", "false", 0, 1, None, [False], {"v": False}],
                         ids=["Off", "texte false", "0", "1", "None", "liste", "objet"])
def test_a_radio_refuses_anything_but_true_or_false(value):
    _open(f.kinds_pdf())
    radio = _radios()[0]
    rev = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        _set(radio, value)
    assert err.value.code == "invalid_value"
    assert document.info()["revision"] == rev and not document.info()["can_undo"]


def _group_xref(doc):
    for w in doc[0].widgets():
        if w.field_name == NATURE:
            return int(doc.xref_get_key(w.xref, "Parent")[1].split()[0]), w.xref
    raise AssertionError("no Nature")


def test_a_read_only_radio_is_not_unchosen():
    doc = pymupdf.open("pdf", f.kinds_pdf())
    parent, first = _group_xref(doc)
    flags = int(doc.xref_get_key(parent, "Ff")[1])
    doc.xref_set_key(parent, "Ff", str(flags | 1))  # bit 1: read only
    on = doc.xref_get_key(first, "AP/N")[1]
    state = [k for k in on.strip("<>").split("/") if k and k.split()[0] != "Off"][0].split()[0]
    doc.xref_set_key(parent, "V", "/" + state)  # the first button chosen
    doc.xref_set_key(first, "AS", "/" + state)
    data = doc.tobytes()
    doc.close()
    _open(data)
    with pytest.raises(DocumentError) as err:
        _set(_radios()[0], False)
    assert err.value.code == "field_readonly"


def test_a_radio_without_appearance_is_refused():
    doc = pymupdf.open("pdf", f.kinds_pdf())
    _parent, first = _group_xref(doc)
    doc.xref_set_key(first, "AP", "null")
    data = doc.tobytes()
    doc.close()
    _open(data)
    radio = [r for r in _radios() if r["xref"] == first][0]
    with pytest.raises(DocumentError) as err:
        _set(radio, False)
    assert err.value.code == "field_no_appearance"
