"""Défaut (passage d'ergonomie, étape 35) : après la conversion, un paragraphe qui garde un mot
resté dans l'image (recette, point 5) ne se retouche plus, et la question posée se contredit.

Recette, point 9 : après conversion, « Modifier la ligne » et « Modifier le paragraphe » marchent
sur la page comme sur un PDF de logiciel ; point 5 : un mot mal lu reste dans l'image et se corrige
par « Corriger le scan ». Parcours de l'humain : une lettre portant un tampon « PAYÉ » sur un mot est
rendue modifiable ; le message de fin dit que 2 mots mal lus restent dans l'image. Il clique ensuite
« Modifier la ligne » sur la ligne suivante du même paragraphe (« douze janvier à quatorze heures… »,
qui ne porte aucun mot resté dans l'image).

Attendu : la ligne s'ouvre à la retouche, comme sur un PDF de logiciel.
Observé : la fenêtre « Cette page est un scan. Rendre son texte modifiable ? » s'ouvre sur une page
déjà convertie ; choisir « Rendre le texte modifiable » répond « Cette page n'est pas un scan : ses
outils de texte la modifient déjà. » et rien ne s'ouvre. Tout le paragraphe est ainsi bloqué.
"""

from __future__ import annotations

import os

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import ocr
from fixtures import e05_pdfs, e35_pdfs

FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def stamped_letter() -> bytes:
    """The letter of the corpus with a red stamp « PAYÉ » written across « rendez-vous »."""
    src = pymupdf.open()
    page = src.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontfile=os.path.join(FONTS, "cour.ttf"))
    page.insert_font(fontname="F1", fontfile=os.path.join(FONTS, "arialbd.ttf"))
    e35_pdfs._write(page, e35_pdfs.LETTER, "F0", 11, 72, 110, 17)
    page.insert_text((340, 234), "PAYÉ", fontsize=16, fontname="F1", color=(0.6, 0, 0))
    return e35_pdfs._scan(src, 300, gray=False)


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    return make_page(server)


def at(page, rect):
    box = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = box["width"] / width
    return {"x": (rect[0] + 0.3 * (rect[2] - rect[0])) * s, "y": (rect[1] + rect[3]) / 2 * s}


def test_line_of_a_paragraph_keeping_a_word_in_the_image_opens_after_conversion(scan_page, ui):
    page = scan_page
    ui.open_bytes(page, "tampon.pdf", stamped_letter())
    ui.wait_open(page, "tampon.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.open_task(page, "Corriger")
    page.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    page.locator("#scanedit-dialog").get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    end = page.locator(".message").filter(has_text="Texte rendu modifiable sur 1 page")
    expect(end).to_have_count(1, timeout=60000)
    # preconditions, read apart: some words stayed in the image, and the page is no scan any more
    assert "restent dans l'image" in end.inner_text() or "reste dans l'image" in end.inner_text()
    assert page.evaluate("Editor.api('/api/scanedit/pages')")["pages"] == []
    analysis = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: 0}})")
    line = next(ln for b in analysis["blocks"] for ln in b["lines"] if ln["text"].startswith("douze janvier"))

    ui.click_command(page, "Modifier la ligne")
    page.locator("#page-image").click(position=at(page, line["display_rect"]))
    zone = page.locator(".e07-zone")
    ask = page.locator("#scanedit-propose")
    # the dialog lives hidden in the page: what counts is which of the two shows
    expect(zone.or_(page.locator("#scanedit-propose[open]"))).to_be_visible(timeout=15000)
    assert not ask.is_visible(), (
        "« Cette page est un scan. Rendre son texte modifiable ? » asked on a page already converted")
    expect(zone).to_contain_text("douze janvier")
