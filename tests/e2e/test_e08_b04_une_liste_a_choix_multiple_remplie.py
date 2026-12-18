"""B04 of step 08: a multiple choice list filled on the page seemed to lose its value.

Defect: test_e08_formulaire_page.py::test_every_kind_typed_on_the_page_is_read_back_by_the_api
failed three times out of five, ``couleurs`` read back as [] after the API had
said Rouge,Bleu. Cause found by a probe that logged every write on the server:
the page sends its nine writes in order and each changes its own field only;
the wait of the tests (``_wait_api``) gave Playwright's wait_for_function an
async predicate, whose promise is truthy at once, so the test read the fields
before the last writes had arrived.

Expected: the wait of the form tests waits until the API says what it waits
for (and fails past its bound), and after the whole sequence of typing every
field holds its value, no write having changed another field.
"""

from __future__ import annotations

import pytest

from app.engine import overlay
from fixtures import e08_formulaires_pdfs as f
from test_e08_formulaire_page import _layer, _open, _wait_api


def test_the_wait_of_the_form_tests_waits_for_what_it_is_told(page, ui):
    _open(page, ui, f.kinds_pdf())
    # nothing can make this true: the wait must give up past its bound, not return
    with pytest.raises(AssertionError):
        _wait_api(page, "(fs) => fs.length === 0")


def test_no_write_of_a_field_changes_another_field(page, ui, monkeypatch):
    real_set = overlay.set_field
    log = []

    def values(doc):
        out = {}
        for x in overlay.list_fields(doc)["fields"]:
            key = x["name"] + ("/" + x["on_state"] if x["kind"] == "radio" else "")
            out[key] = x.get("values", x["value"])
        return out

    def set_field(doc, page, xref, value):
        name = next(w.field_name for w in doc[page].widgets() if w.xref == xref)
        before = values(doc)
        real_set(doc, page, xref, value)
        after = values(doc)
        log.append((name, value, sorted(k for k in after if after[k] != before[k])))

    monkeypatch.setattr(overlay, "set_field", set_field)

    _open(page, ui, f.kinds_pdf())
    layer = _layer(page)
    layer.get_by_label("nom", exact=True).click()
    page.keyboard.type("Jeanne Martin")
    page.keyboard.press("Tab")
    page.keyboard.type("Ligne une")
    page.keyboard.press("Enter")
    page.keyboard.type("x" * 60)
    layer.get_by_label("accord").click()
    layer.get_by_label("optin").click()
    layer.get_by_label("Nature : Résidence secondaire").click()
    layer.get_by_label("Nature : Parts de SCI").click()
    layer.get_by_label("ville", exact=True).select_option("Lyon")
    libre = layer.get_by_label("ville_libre")
    libre.fill("Nantes")
    libre.press("Enter")
    layer.get_by_label("couleurs").select_option(["Rouge", "Bleu"])

    remarque = ("Ligne une\n" + "x" * 60)[:40]
    want = {"nom": "Jeanne Martin", "remarque": remarque, "accord": True, "optin": True,
            "Nature/Résidence principale": False, "Nature/Résidence secondaire": False,
            "Nature/Parts de SCI": True, "ville": ["Lyon"], "ville_libre": ["Nantes"],
            "couleurs": ["Rouge", "Bleu"]}
    fields = _wait_api(page, "(fs) => fs.find((x) => x.name === 'couleurs').values.join() === 'Rouge,Bleu'")
    got = {x["name"] + ("/" + x["on_state"] if x["kind"] == "radio" else ""): x.get("values", x["value"])
           for x in page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")}
    assert fields is not None
    assert {k: got.get(k) for k in want} == want
    assert [name for name, _, _ in log] == ["nom", "remarque", "accord", "optin", "Nature", "Nature",
                                            "ville", "ville_libre", "couleurs"]
    stray = [(name, value, changed) for name, value, changed in log
             if any(k.split("/")[0] != name for k in changed)]
    assert not stray, stray
