"""Step 30, B08: a proposal covered by a field is no longer offered, whatever put the field there.

Recette 30, point 2: no proposal covers a field present. The validator's test
(test_e30_proposition_sous_un_champ_trace.py) draws a field over a proposal; this one closes the
category on the flat form of tests/fixtures/e30_pdfs.py: a field created by a click on a proposal,
its copy by Ctrl+glisser onto another proposal, the copy deleted (the proposal comes back) then
given back by « Annuler » (it goes again), a field posed by a click of the type « Texte »; the
count of the panel follows, and « Tout créer » makes no field over a field of the page.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e30_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
PROPOSAL = "#formprep-layer .e30-prop"


def _until(page, expr, arg=None, timeout=10.0):
    for _ in range(int(timeout * 10)):
        if page.evaluate(expr, arg):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"still false after {timeout} s: {expr}")


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _wait_fields(page, n):
    _until(page, "(n) => Editor.api('/api/formprep/fields').then(d => d.fields.length === n)", arg=n)


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return box["x"] + x * s, box["y"] + y * s


def _scale(page):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    return page.locator("#page-image").bounding_box()["width"] / width


def _proposal(page, name):
    return page.locator(PROPOSAL + f'[data-name="{name}"]')


def _overlap(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > 0.5 and min(a[3], b[3]) - max(a[1], b[1]) > 0.5


def _said(page, n):
    expect(page.locator(FOUND)).to_contain_text(f"Page 1 : {n} propositions")


def test_a_proposal_under_a_field_is_hidden_however_the_field_came(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    expect(page.locator(PROPOSAL)).to_have_count(9)
    # a click on « Nom » creates its field, chosen
    _proposal(page, "Nom").click()
    _wait_fields(page, 1)
    expect(page.locator(PROPOSAL)).to_have_count(8)
    _said(page, 8)
    # its copy by Ctrl+glisser 30 points down lands on « Prénom »
    box = page.locator('.e29-field[data-name="Nom"]').bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    s = _scale(page)
    page.keyboard.down("Control")
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 7):
        page.mouse.move(x, y + i * 5 * s)
    page.mouse.up()
    page.keyboard.up("Control")
    _wait_fields(page, 2)
    (copy,) = [f for f in _fields(page) if f["name"] != "Nom"]
    if not _overlap(copy["rect"], (100, 134, 300, 152)):
        raise RuntimeError(f"precondition: the copy lies on the stroke of Prénom, read {copy}")
    expect(_proposal(page, "Prénom")).to_have_count(0)
    _said(page, 7)
    # the copy deleted, « Prénom » is offered again; « Annuler » gives the copy back and hides it
    page.locator(f'.e29-field[data-name="{copy["name"]}"]').click()
    page.keyboard.press("Delete")
    _wait_fields(page, 1)
    expect(_proposal(page, "Prénom")).to_have_count(1)
    _said(page, 8)
    page.locator("#btn-undo").click()
    _wait_fields(page, 2)
    expect(_proposal(page, "Prénom")).to_have_count(0)
    _said(page, 7)
    # a field posed by a click of the type « Texte » on the stroke of « Ville »
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()
    page.mouse.click(*_at(page, 120, 206))
    _wait_fields(page, 3)
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()  # the type let go
    fields = _fields(page)
    offered = page.evaluate("[...document.querySelectorAll('#formprep-layer .e30-prop')].map(p => p.dataset.name)")
    rects = {name: rect for name, _k, _m, rect in e30_pdfs.EXPECTED}
    covered = [n for n in offered if any(_overlap(f["rect"], rects[n]) for f in fields)]
    assert covered == [], (covered, fields)
    assert "Ville" not in offered, offered
    # « Tout créer » makes the proposals offered, none over a field
    page.locator(FOUND).get_by_role("button", name="Tout créer", exact=True).click()
    _wait_fields(page, 3 + len(offered))
    fields = _fields(page)
    stacked = [(f["name"], g["name"]) for i, f in enumerate(fields) for g in fields[i + 1:]
               if _overlap(f["rect"], g["rect"])]
    assert stacked == [], (stacked, fields)
