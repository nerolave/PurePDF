"""Step 23, B20 (RT1): the warning of a text whose font is missing says « la police par défaut est proposée ».

Defect: a text of « Texte » reopened in a PDF whose font is not installed on this PC shows « La
police « X » n'est pas installée sur ce PC : la police par défaut est proposée. »: the passive
voice and the vague « proposée » (nothing is offered to choose) go against the writing charter
(R5, active voice and a concrete subject).

Expected (recette 23, point 12): the warning says « la police par défaut la remplace ».
"""

from __future__ import annotations

import json

import pymupdf
from playwright.sync_api import expect

import test_e19_texte_reeditable as T


def test_missing_font_warning_says_the_default_font_replaces_it(page, ui, tmp_path):
    T._open(page, ui)
    T._add(page, ui, "Police absente")
    target = tmp_path / "e23-police.pdf"
    T._save_as(page, target)
    data = target.read_bytes()
    pdf = pymupdf.open(stream=data, filetype="pdf")
    key = json.loads(next(pdf.xref_get_key(x, "EditeurPDFTexte")[1]
                          for x, _n, r, _b in pdf[0].get_xobjects() if r == 0))
    pdf.close()
    missing = T._forged(data, json.dumps({**key, "font": "win:absente-e23.ttf", "font_name": "Absente"}))
    T._open(page, ui, missing, name="police.pdf")
    obj = T._one(page, "Police absente")
    if obj.get("missing_font") != "Absente":
        raise RuntimeError(f"precondition: the font of the text is not missing: {obj.get('missing_font')!r}")
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    warning = page.locator(".e19-missing")
    expect(warning).to_be_visible()
    expect(warning).to_have_text(
        "La police « Absente » n'est pas installée sur ce PC\u00a0: la police par défaut la remplace.")
