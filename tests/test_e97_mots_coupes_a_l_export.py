"""Step 97, 62/B02: a word cut at the end of a line comes out whole in Markdown and HTML."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import exporter


def _doc(*blocks: list[str], size: float = 11) -> pymupdf.Document:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 80
    for lines in blocks:
        for line in lines:
            page.insert_text((72, y), line, fontsize=size)
            y += size * 1.2
        y += 40
    return doc


def _text(doc: pymupdf.Document, fmt: str) -> str:
    return "".join(exporter.render(doc, list(range(doc.page_count)), fmt).chunks)


@pytest.mark.parametrize("fmt", ["md", "html"])
@pytest.mark.parametrize("lines, wanted", [
    (["Voici une infor-", "mation importante."], "une information importante"),
    (["Il viendra peut-", "être demain."], "viendra peut-être demain"),       # a compound
    (["Le rapport de Jean-", "Pierre est clair."], "de Jean-Pierre est"),     # a capital after it
    (["Une ligne simple", "continue ici."], "simple continue ici"),
    (["Le prix baisse -", "enfin un peu."], "baisse - enfin"),                # a dash, not a hyphen
])
def test_two_lines_of_a_paragraph(fmt, lines, wanted):
    out = _text(_doc(lines), fmt).replace("\\-", "-")
    assert wanted in out


def test_a_compound_written_whole_elsewhere_keeps_its_hyphen():
    out = _text(_doc(["Un porte-monnaie noir."], ["Il cherche son porte-", "monnaie rouge."]), "html")
    assert "son porte-monnaie rouge" in out


def test_the_style_of_the_two_halves_stays():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 80), "Une infor-", fontname="hebo", fontsize=11)
    page.insert_text((72, 93), "mation grasse", fontname="hebo", fontsize=11)
    page.insert_text((72, 200), "Du texte ordinaire en plus grand nombre de lettres.", fontsize=11)
    assert "<strong>Une information grasse</strong>" in _text(doc, "html")


def test_a_heading_cut_in_two_lines():
    doc = _doc(["Du texte ordinaire, bien plus long que le titre de la page."])
    doc[0].insert_text((72, 400), "Grande infor-", fontsize=22)
    doc[0].insert_text((72, 425), "mation", fontsize=22)
    assert "# Grande information" in _text(doc, "md")


def test_the_plain_text_keeps_its_lines():
    assert "infor-\nmation" in _text(_doc(["Voici une infor-", "mation importante."]), "txt")
