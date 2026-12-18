"""Defect B01 of step 19 (recette point 14): the tools that correct the text of the page
refused a text of the editor only while the page held the list of the texts at the current
revision.

``layerHit`` of app/static/overlay.js gave null as long as /api/textlayer/list had not
answered for the current revision, and ``loadLayer`` swallowed a failure of that request:
in that time a click with « Corriger le texte » went on to textedit.js, which chose the word
of the text of the editor, and « Remplacer » wrote over it.

Expected: nothing is ever written over a text of the editor. The page waits for the list
and refuses when it does not come (it fails closed); the routes of the tools refuse too
(tests/test_e19_b01_refus_serveur.py, the server side alone).

The list is held (``page.route``) from before the text is laid, so the page never has it
at the revision of the click: answered late, or failing.
"""

from __future__ import annotations

import httpx
import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T

UNREAD = "La liste des textes ajoutés n'a pas pu être lue"


def _held_list(page, how):
    held = []

    def handle(route):
        if how == "abort":
            route.abort()
        else:
            held.append(route)

    page.route("**/api/textlayer/list", handle)
    return held


@pytest.mark.parametrize("how", ["late", "abort"])
@pytest.mark.parametrize("tool", ["Corriger le texte", "Modifier le paragraphe"])
def test_correct_refused_while_the_list_is_late_or_failing(page, server, ui, tool, how):
    T._open(page, ui)
    held = _held_list(page, how)
    T._add(page, ui, "Intouchable")
    revision = T._doc(page)["revision"]
    # the object, read from the route by the test (the requests of the page are held)
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        objs = client.post("/api/textlayer/list", json={}).json()["objects"]
    obj = next(o for o in objs if o["editable"] and o["settings"]["text"] == "Intouchable")
    ui.command(page, tool).click()
    expect(ui.command(page, tool)).to_have_attribute("aria-pressed", "true")
    page.mouse.click(*T._centre(page, obj))
    page.wait_for_timeout(800)
    # before the fix the click went on: « Corriger le texte » opened the word, and its
    # « Remplacer » wrote over the text of the editor
    field = page.get_by_label("Nouveau texte")
    if field.count() and field.is_visible():
        field.fill("Écrasé")
        field.press("Enter")
        page.wait_for_timeout(800)
    for route in held:
        route.continue_()
    page.unroute("**/api/textlayer/list")
    page.wait_for_timeout(300)
    doc = T._doc(page)
    assert doc["revision"] == revision, ("written", doc["revision"], revision, doc["undo_label"])
    expected = T.REFUSED if how == "late" else UNREAD
    expect(page.locator(".message.error", has_text=expected)).to_have_count(1)
    assert T._one(page, "Intouchable")["settings"] == obj["settings"]
    words = page.evaluate("""Editor.api('/api/textedit/locate', {json: {page: 0, points: [[%f, %f]]},
                             quiet: true}).then(r => r.text, () => null)""" % (
        (obj["rect"][0] + obj["rect"][2]) / 2, (obj["rect"][1] + obj["rect"][3]) / 2))
    assert words == "Intouchable", words
