"""Step 30, ergonomics validator round 1: a proposal stays under a field drawn over it, « Tout créer » doubles it.

Defect: on the flat form of tests/fixtures/e30_pdfs.py, « Détecter les champs » proposes « Prénom » on
the stroke [100, 134, 300, 152]. The user, proposals still shown, presses the type « Texte » and draws a
field over that stroke. The proposal « Prénom » stays drawn under the new field, and « Tout créer » then
creates a second field « Prénom » on exactly the same rectangle: two fields stacked, one hiding the
other in « Remplir ».

Expected (recette 30, point 2: no proposal covers a field already present; two proposals do not cover
each other): once a field covers a proposal, that proposal is no longer offered, and « Tout créer »
creates no field over a field of the page. Any correction that keeps the fields apart passes.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e30_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
PROPOSAL = "#formprep-layer .e30-prop"


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _until_count(page, n):
    for _ in range(100):
        if len(_fields(page)) == n:
            return
        page.wait_for_timeout(100)
    raise RuntimeError(f"precondition: {n} fields on the page")


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return round(box["x"] + x * s), round(box["y"] + y * s)


def _overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(w, 0) * max(h, 0)


def test_tout_creer_makes_no_field_over_a_field_drawn_on_a_proposal(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    expect(page.locator(PROPOSAL)).to_have_count(len(e30_pdfs.EXPECTED))
    # the user draws a text field over the stroke of « Prénom »
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()
    a, b = _at(page, 100, 134), _at(page, 300, 152)
    page.mouse.move(*a)
    page.mouse.down()
    page.mouse.move(*b, steps=5)
    page.mouse.up()
    _until_count(page, 1)
    drawn = _fields(page)[0]["rect"]
    if _overlap(drawn, (100, 134, 300, 152)) < 0.8 * 200 * 18:
        raise RuntimeError(f"precondition: the field drawn covers the stroke of Prénom, read {drawn}")
    page.keyboard.press("Escape")  # the field let go, the proposals stay
    page.locator(FOUND).get_by_role("button", name="Tout créer", exact=True).click()
    for _ in range(100):
        if page.locator(PROPOSAL).count() == 0 and len(_fields(page)) >= len(e30_pdfs.EXPECTED) - 1:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(500)
    fields = _fields(page)
    stacked = [(f["name"], g["name"]) for i, f in enumerate(fields) for g in fields[i + 1:]
               if _overlap(f["rect"], g["rect"]) > 0.5 * min((f["rect"][2] - f["rect"][0]) * (f["rect"][3] - f["rect"][1]),
                                                           (g["rect"][2] - g["rect"][0]) * (g["rect"][3] - g["rect"][1]))]
    assert stacked == [], (stacked, [(f["name"], f["rect"]) for f in fields])
