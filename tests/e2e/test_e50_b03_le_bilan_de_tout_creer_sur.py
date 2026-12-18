"""Step 50, validator t1 (ergonomics): the result of « Tout créer sur le document » counts a page
whose fields were already created as a page « sans champ ».

Recette 50, point 7: the result says the pages without any field detected (« 214 champs créés
sur 25 pages, 2 pages sans champ »). The natural sequence « Tout créer » on page 1, then « Tout
créer sur le document », ends on « 18 champs créés sur 2 pages, 2 pages sans champ. » for a
document of 4 pages where only page 3 is blank: page 1, which carries its 9 fields, is told
« sans champ » (formprep.js: ``without = start.count - made``).

Expected: the number of pages said « sans champ » is the number of pages that really carry no
field after the creation (1 here), or the message names page 1 otherwise; it never counts it as a
page without field.
"""

from __future__ import annotations

import re

from playwright.sync_api import expect

from fixtures import e50_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
PER_PAGE = e50_pdfs.PROPOSALS_PER_PAGE


def _fields(page) -> list:
    return page.evaluate("async () => (await Editor.api('/api/formprep/fields')).fields")


def _wait_fields(page, n):
    for _ in range(100):
        if len(_fields(page)) == n:
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"{len(_fields(page))} fields, {n} expected")


def test_a_page_created_before_is_not_told_without_field(page, ui):
    ui.open_bytes(page, "fiches.pdf", e50_pdfs.flat_pages(4, blank=(2,)))
    ui.wait_open(page, "fiches.pdf", 4)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    expect(page.locator(FOUND)).to_contain_text("Page 1 : 9 propositions")
    page.locator(FOUND).get_by_role("button", name="Tout créer", exact=True).click()
    _wait_fields(page, PER_PAGE)
    page.locator(FOUND).get_by_role("button", name="Tout créer sur le document", exact=True).click()
    _wait_fields(page, 3 * PER_PAGE)
    message = page.locator(".message.success").last
    expect(message).to_contain_text("champs créés")
    text = message.inner_text()
    fields = _fields(page)
    really_without = sum(1 for n in range(4) if not any(f["page"] == n for f in fields))
    # precondition read on the document itself: only page 3 is without field
    assert really_without == 1, fields
    m = re.search(r"(\d+) pages? sans champ", text)
    told_without = int(m.group(1)) if m else 0
    assert told_without == really_without, (text, really_without)
