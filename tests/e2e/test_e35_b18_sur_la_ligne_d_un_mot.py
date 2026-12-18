"""Défaut (passage d'ergonomie, étape 35, tour 2) : après conversion d'une lettre portant un tampon
« PAYÉ » sur « rendez-vous », « Modifier la ligne » sur la ligne du tampon (« Je vous confirme par la
présente notre … du mardi ») ouvre la zone, laisse taper la retouche, puis la refuse en disant :
« Un mot de ce texte est resté dans l'image et touche un autre mot (un tampon, une rature) : il ne
peut pas être effacé seul. Modifiez les autres lignes avec « Modifier la ligne ». »

L'humain est déjà dans « Modifier la ligne », sur cette ligne : le message le renvoie à l'outil qu'il
vient d'employer, sans lui dire quoi faire pour cette ligne-ci (« Corriger le texte » mot par mot, ou
« Corriger le scan » pour le mot du tampon, recette points 5 et 8). Recette, point 9 : après
conversion, la ligne se retouche comme sur un PDF de logiciel ; à défaut, le refus doit indiquer une
voie qui marche.

Attendu : la ligne se modifie, ou le refus nomme une voie autre que « Modifier la ligne ».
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
    return {"x": (rect[0] + 20) * s, "y": (rect[1] + rect[3]) / 2 * s}


def test_the_refusal_of_the_stamped_line_names_another_way_than_the_line_tool(scan_page, ui):
    page = scan_page
    ui.open_bytes(page, "tampon.pdf", stamped_letter())
    ui.wait_open(page, "tampon.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.open_task(page, "Corriger")
    page.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    page.locator("#scanedit-dialog").get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    end = page.locator(".message").filter(has_text="Texte rendu modifiable sur 1 page")
    expect(end).to_have_count(1, timeout=60000)
    # preconditions, read apart: some words stayed in the image, the page is no scan any more
    assert "dans l'image" in end.inner_text()
    assert page.evaluate("Editor.api('/api/scanedit/pages')")["pages"] == []
    analysis = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: 0}})")
    line = next(ln for b in analysis["blocks"] for ln in b["lines"] if ln["text"].startswith("Je vous confirme"))

    ui.click_command(page, "Modifier la ligne")
    page.locator("#page-image").click(position=at(page, line["display_rect"]))
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible(timeout=15000)
    expect(zone).to_contain_text("Je vous confirme")
    errors_before = page.locator(".message.error").count()
    zone.click()
    page.keyboard.press("End")
    page.keyboard.type(" prochain")
    page.keyboard.press("Control+Enter")
    error = page.locator(".message.error")
    page.wait_for_function(
        f"!document.querySelector('.e07-zone') || document.querySelectorAll('.message.error').length > {errors_before}",
        timeout=15000)
    if page.locator(".e07-zone").count() == 0:
        return  # the line was changed: the defect is gone
    said = error.nth(errors_before).inner_text()
    assert "« Modifier la ligne »" not in said, (
        "the line tool, refused on this very line, sends the human back to « Modifier la ligne »: " + said)
