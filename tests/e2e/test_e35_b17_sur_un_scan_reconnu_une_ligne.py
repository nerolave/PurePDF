"""Défaut (passage d'ergonomie, étape 35, tour 2) : sur un scan reconnu (« Reconnaissance Textuelle du document (OCR) »),
une ligne que l'humain a lui-même écrite par « Ajouter » (vrai texte visible, encre propre) ne
s'ouvre plus à « Modifier la ligne » : la question « Cette page est un scan. Rendre son texte
modifiable ? » s'interpose depuis le correctif de B16 (richtext.js : ``scanPage(point.page) || ...``).

Recette, point 8 : la conversion est proposée, jamais imposée ; vocabulaire et correctif du
2026-11-25 (``fix/richtext-faux-scan``) : un texte visible sur une image n'est pas un scan, il se
modifie comme tout texte. Avant B16 (et au commit de départ a1ae36f), ce bloc, ``scan: False``,
s'ouvrait aussitôt. Désormais les trois voies sont : « Fermer » (rien), « Corriger le scan » (qui
prend un seul mot, ici « le », et dit remplacer « un mot dans l'image » alors que ce mot n'est pas
dans l'image), ou convertir toute la page (police de remplacement sur tout le scan) pour retoucher
une ligne qui n'a jamais été un scan.

Attendu : la zone d'édition s'ouvre sur « Reçu le 3 février, dossier 2041 », sans question.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import document, ocr, overlay, scanedit
from fixtures import e05_pdfs, e35_pdfs

ADDED = "Reçu le 3 février, dossier 2041"


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    return make_page(server)


def recognised_scan_with_added_line() -> bytes:
    """The letter of the corpus recognised by step 05, then a line written by « Ajouter » (step 03)."""
    document.open_bytes(e35_pdfs.letter(300).data, name="prep.pdf")
    ocr.recognise()
    with document.locked() as doc:
        overlay.insert_text(doc, 0, 72, 760, ADDED, "helv", 11, (0, 0, 0.6))
        data = document._snapshot(doc)
    document.close()
    return data


def at(page, x, y):
    box = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = box["width"] / width
    return {"x": x * s, "y": y * s}


def test_a_line_added_on_a_recognised_scan_opens_without_the_question(scan_page, ui):
    page = scan_page
    ui.open_bytes(page, "ajout.pdf", recognised_scan_with_added_line())
    ui.wait_open(page, "ajout.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    # preconditions, read apart: the page is still a scanned page, the added line is no scan block
    assert scanedit.scanned()["pages"] == [0]
    analysis = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: 0}})")
    block = next(b for b in analysis["blocks"] if b["text"].startswith("Reçu le"))
    assert block["scan"] is False and block["editable"] is True
    ui.open_task(page, "Corriger")
    ui.click_command(page, "Modifier la ligne")
    r = block["lines"][0]["display_rect"]
    page.locator("#page-image").click(position=at(page, r[0] + 30, (r[1] + r[3]) / 2))
    zone = page.locator(".e07-zone")
    expect(zone.or_(page.locator("#scanedit-propose[open]"))).to_be_visible(timeout=15000)
    assert not page.locator("#scanedit-propose").is_visible(), (
        "« Cette page est un scan » asked before a line the human wrote himself (own ink, scan False)")
    expect(zone).to_have_text(ADDED)
